#!/usr/bin/env python3
"""Проверка AT-клиента через псевдотерминал."""
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import pty
import select
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

SCRIPT = Path(__file__).with_name("fleur-lte-at.py")

spec = importlib.util.spec_from_file_location("fleur_lte_at", SCRIPT)
client = importlib.util.module_from_spec(spec)
spec.loader.exec_module(client)


class TestAT(unittest.TestCase):
    def run_modem(self, registered=True, activate=False, reject=False):
        master, slave = pty.openpty()
        commands = []
        stop = threading.Event()
        active = False

        def emulate():
            nonlocal active
            pending = b""
            while not stop.is_set():
                if not select.select([master], [], [], 0.1)[0]:
                    continue
                try:
                    pending += os.read(master, 4096)
                except OSError:
                    break
                while b"\r" in pending:
                    command, pending = pending.split(b"\r", 1)
                    command = command.decode()
                    commands.append(command)
                    responses = {
                        "AT": "",
                        "AT+CPIN?": "+CPIN: READY",
                        "AT+CEREG?": "+CEREG: 2," + ("1" if registered else "2"),
                        "AT+CGDCONT?": '+CGDCONT: 1,"IP","example"',
                        "AT+CGACT?": "+CGACT: 1," + str(int(active)),
                        "AT+CGACT=1,1": "",
                        "AT+CGPADDR=1": '+CGPADDR: 1,"10.23.4.5"',
                    }
                    result = responses.get(command)
                    if command == "AT+CGACT=1,1":
                        if reject:
                            result = None
                        else:
                            active = True
                    payload = ("\r\n+CMTI: 1\r\n" + (result or "") +
                               ("\r\nERROR\r\n" if result is None else "\r\nOK\r\n")).encode()
                    os.write(master, payload[:7])
                    os.write(master, payload[7:])

        thread = threading.Thread(target=emulate, daemon=True)
        thread.start()
        try:
            args = [sys.executable, str(SCRIPT), "--port", os.ttyname(slave)]
            if activate:
                args.append("--activate")
            result = subprocess.run(args, capture_output=True, text=True, timeout=10)
            return result, commands
        finally:
            stop.set()
            thread.join(timeout=2)
            os.close(master)
            os.close(slave)

    def read_interface(self, chunks):
        sent = []
        def write(fd, data):
            sent.append(bytes(data))
            return len(data)
        with patch.object(client.os, "write", side_effect=write), \
                patch.object(client.os, "read", side_effect=chunks), \
                patch.object(client.select, "select", return_value=([99], [], [])):
            result = client.AT(99).pdn_interface(0)
        self.assertEqual(sent, [b'AT+EPDN=0,"ifst",4\r', b'AT+CGACT?\r'])
        return result

    echo = b'AT+EPDN=0,"ifst",4\r\r\n'
    event = b'+EAPNINFO: EPDN, "at", 0, 4, "IPv4", 5, 4, 0, 0, 0\r\n'
    status = b'AT+CGACT?\r\n+CGACT: 0,1\r\n+CGACT: 1,0\r\nOK\r\n'

    def test_epdn_event_has_no_final_ok(self):
        chunks = [self.echo + b'+CMTI: "SM",1\r\n' + self.event[:8],
                  self.event[8:], self.status[:4], self.status[4:]]
        self.assertEqual(self.read_interface(chunks), (5, [["0", "1"], ["1", "0"]]))

    def test_epdn_rejects_stale_or_unframed_replies(self):
        for start, end in ((b"", self.status), (self.echo * 2, self.status),
                           (self.echo, b"OK\r\n" + self.status),
                           (self.echo, self.status.split(b"\n", 1)[1]),
                           (self.echo, self.event + self.status),
                           (self.echo, b"AT+CGACT?\r\nOK\r\n")):
            with self.subTest(start=start, end=end), self.assertRaises(client.ModemError):
                self.read_interface([start + self.event, end])

    def test_epdn_rejects_wrong_context_family_and_port(self):
        for bad in (self.event.replace(b'"at", 0', b'"at", 1'),
                    self.event.replace(b"IPv4", b"IPv6"), self.event.replace(b", 5,", b", 05,"),
                    self.event.replace(b", 5,", b", x,"), self.event.replace(b"4, 0,", b"6, 0,")):
            with self.subTest(event=bad), self.assertRaises(ValueError):
                self.read_interface([self.echo + bad, self.status])

    def test_disconnect_trailing_result_does_not_shift_channel_or_mask(self):
        for late in (b"OK", b"ERROR", b"+CME ERROR: 57"):
            chunks = [b"AT+EAPNACT=0,0,1\r\nERROR\r\n" + late + b"\r\n",
                      b"AT+ESUO?\r\r\n+ESUO: 5, 4\r\nOK\r\n",
                      b"+CGACT: 0,0\r\nOK\r\nAT+CG",
                      b"ACT?\r\n+CGACT: 0,1\r\nOK\r\n",
                      b"AT+EFUN?\r\n+EFUN: 3\r\nOK\r\n"]
            with self.subTest(late=late), patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                    patch.object(client.os, "read", side_effect=chunks), \
                    patch.object(client.select, "select", return_value=([99], [], [])):
                modem = client.AT(99)
                with self.assertRaises(client.ModemError):
                    modem.command("AT+EAPNACT=0,0,1", "+EAPNACT:")
                self.assertEqual(modem.confirmed_query("AT+ESUO?", "+ESUO:"), ["5, 4"])
                self.assertEqual(modem.confirmed_query("AT+CGACT?", "+CGACT:"), ["0,1"])
                self.assertEqual(modem.command("AT+EFUN?", "+EFUN:"), ["3"])
                self.assertFalse(modem.pending)

    def test_disconnect_requires_own_echo_and_status(self):
        for reply in (b"+CGACT: 0,0\r\nOK\r\n", b"AT+CGACT?\r\nOK\r\n",
                      b"AT+CGACT?\r\nAT+CGACT?\r\n+CGACT: 0,0\r\nOK\r\n",
                      b"AT+CGACT?\r\nERROR\r\n"):
            with self.subTest(reply=reply), patch.object(client.os, "write", return_value=10), \
                    patch.object(client.os, "read", side_effect=[reply, b""]), \
                    patch.object(client.select, "select", return_value=([99], [], [])):
                with self.assertRaises(client.ModemError):
                    client.AT(99).confirmed_query("AT+CGACT?", "+CGACT:")
        with patch.object(client.os, "write") as write, self.assertRaises(ValueError):
            client.AT(99).confirmed_query("AT+CFUN=0", "+CFUN:")
        write.assert_not_called()

    def test_disconnect_query_timeout_ignores_unmatched_ok(self):
        with patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                patch.object(client.os, "read", return_value=b"OK\r\n"), \
                patch.object(client.select, "select", side_effect=[([99], [], []), ([], [], [])]):
            with self.assertRaisesRegex(client.ModemError, "тайм-аут"):
                client.AT(99).confirmed_query("AT+CGACT?", "+CGACT:")

    def test_voice_empty_reply_requires_own_echo(self):
        with patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                patch.object(client.os, "read", return_value=b"OK\r\nAT+CLCC\r\nOK\r\n"), \
                patch.object(client.select, "select", return_value=([99], [], [])):
            self.assertEqual(client.AT(99).confirmed_query("AT+CLCC", "+CLCC:"), [])
        with patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                patch.object(client.os, "read", return_value=b"OK\r\n"), \
                patch.object(client.select, "select", side_effect=[([99], [], []), ([], [], [])]):
            with self.assertRaisesRegex(client.ModemError, "тайм-аут"):
                client.AT(99).confirmed_voice_command("AT+CHUP")
        with patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                patch.object(client.os, "read", return_value=b"AT+CHUP\r\nOK\r\n"), \
                patch.object(client.select, "select", return_value=([99], [], [])):
            self.assertEqual(client.AT(99).confirmed_voice_command("AT+CHUP"), [])
        with self.assertRaises(ValueError):
            client.AT(99).confirmed_voice_command("ATD123;AT+CFUN=0")
        with patch.object(client.os, "write", side_effect=lambda fd, b: len(b)), \
                patch.object(client.os, "read", return_value=b"ATD112;\r\nNO CARRIER\r\n"), \
                patch.object(client.select, "select", return_value=([99], [], [])):
            with self.assertRaisesRegex(client.ModemError, "отклонил голосовую"):
                client.AT(99).confirmed_voice_command("ATD112;")

    def test_voice_deadlines(self):
        cases = [("ATD123;", {}, 60), ("ATD+123;", {}, 60),
                 ("ATD123;", {"timeout": 7}, 7), ("ATA", {}, 15),
                 ("AT+CHUP", {}, 15), ("AT+VTS=1", {}, 15)]
        for command, options, expected in cases:
            with self.subTest(command=command, options=options), \
                    patch.object(client.time, "monotonic", return_value=100), \
                    patch.object(client.os, "write", side_effect=lambda fd, b: len(b)) as write, \
                    patch.object(client.select, "select", return_value=([], [], [])) as poll:
                with self.assertRaisesRegex(client.ModemError, "тайм-аут ответа"):
                    client.AT(99).confirmed_voice_command(command, **options)
                poll.assert_called_once_with([99], [], [], expected)
                write.assert_called_once()

    def test_dial_late_ok(self):
        # На Redmi эхо заканчивается CR, а перевод строки приходит с ответом.
        with patch.object(client.time, "monotonic", return_value=0) as clock, \
                patch.object(client.os, "write", side_effect=lambda fd, b: len(b)) as write, \
                patch.object(client.os, "read", side_effect=[b"ATD123;\r", b"\r\nOK\r\n"]), \
                patch.object(client.select, "select") as poll:
            def ready(readers, writers, errors, remaining):
                delay = 20 if clock.return_value else 1
                if delay >= remaining:
                    return [], [], []
                clock.return_value += delay
                return readers, [], []

            poll.side_effect = ready
            self.assertEqual(client.AT(99).confirmed_voice_command("ATD123;"), [])
            self.assertEqual(poll.call_args.args[-1], 59)
            write.assert_called_once()

    def test_error_code_without_command_arguments(self):
        for reply, code in ((b"+CME ERROR: 57", 57), (b"+CMS ERROR: 500", 500),
                            (b"ERROR", None), (b"+CME ERROR: text", None)):
            with patch.object(client.os, "write", return_value=1), \
                    patch.object(client.select, "select", return_value=([42], [], [])), \
                    patch.object(client.os, "read", return_value=b"\r\n" + reply + b"\r\n"):
                with self.assertRaises(client.ModemError) as caught:
                    client.AT(42).command('AT+EAPNACT=1,"private"', "unused")
                self.assertEqual(caught.exception.code, code)
                self.assertEqual(caught.exception.family, reply[1:4].decode() if code else None)
                self.assertNotIn("private", str(caught.exception))

    def test_ccci_no_pollout(self):
        with patch.object(client.os, "write", side_effect=[BlockingIOError(), 1, 2]) as write, \
                patch.object(client.time, "sleep") as sleep, \
                patch.object(client.select, "select", return_value=([42], [], [])) as poll, \
                patch.object(client.os, "read", return_value=b"AT\r\r\nOK\r\n"):
            self.assertEqual(client.AT(42).command("AT", "unused"), [])
        self.assertEqual([bytes(c.args[1]) for c in write.call_args_list],
                         [b"AT\r", b"AT\r", b"T\r"])
        sleep.assert_called_once()
        self.assertEqual(poll.call_count, 1)
        self.assertEqual(poll.call_args.args[:2], ([42], []))

    def test_ccci_write_deadline(self):
        with patch.object(client.os, "write", side_effect=BlockingIOError()), \
                patch.object(client.time, "monotonic", side_effect=[0, 0.5, 1.1]), \
                patch.object(client.time, "sleep"):
            with self.assertRaisesRegex(client.ModemError, "тайм-аут записи"):
                client.AT(42).command("AT", "unused", timeout=1)
        with patch.object(client.os, "write", return_value=0):
            with self.assertRaisesRegex(client.ModemError, "не принял"):
                client.AT(42).command("AT", "unused")

    def test_read_only(self):
        result, commands = self.run_modem()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(json.loads(result.stdout)["active"])
        self.assertNotIn("AT+CGACT=1,1", commands)

    def test_activate(self):
        result, commands = self.run_modem(activate=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["addresses"], ["10.23.4.5"])
        self.assertIn("AT+CGACT=1,1", commands)

    def test_unregistered(self):
        result, commands = self.run_modem(registered=False, activate=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("AT+CGACT=1,1", commands)

    def test_rejected(self):
        result, _ = self.run_modem(activate=True, reject=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("отклонил", result.stderr)

    def test_character_device_without_termios(self):
        result = {"registered": True, "active": False}
        with patch.object(sys, "argv", ["client", "--port", "/dev/ttyC0"]), \
             patch.object(client.os, "open", return_value=42), \
             patch.object(client.os, "close"), \
             patch.object(client.os, "isatty", return_value=False), \
             patch.object(client.fcntl, "flock"), \
             patch.object(client, "inspect", return_value=result), \
             contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(client.main(), 0)
        self.assertEqual(json.loads(output.getvalue()), result)

    def test_network_verification(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args)
            outputs = {
                "ip": '[{"addr_info":[{"local":"10.23.4.5"}]}]' if "address" in args
                      else '[{"dst":"default","gateway":"10.23.4.1"}]',
                "ping": "",
                "curl": "200",
            }
            return SimpleNamespace(returncode=0, stdout=outputs[args[0]])

        with patch.object(client.subprocess, "run", side_effect=run):
            result = client.verify_network("ccmni0", ["10.23.4.5"])
        self.assertTrue(result["gateway_ping"])
        self.assertTrue(result["https"])
        self.assertIn(["ping", "-n", "-I", "ccmni0", "-c", "1", "-W", "3", "10.23.4.1"], calls)
        self.assertIn("--interface", calls[-1])

    def test_apn_database_requires_unique_public_default(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "apns.xml"
            path.write_text('<apns>'
                            '<apn mcc="250" mnc="01" apn="internet.example" type="default,supl"/>'
                            '<apn mcc="250" mnc="01" apn="ims.example" type="ims"/>'
                            '<apn mcc="250" mnc="01" apn="private.example" type="default" mvno_type="spn"/>'
                            '<apn mcc="250" mnc="01" apn="auth.example" type="default" password="test"/>'
                            '</apns>')
            self.assertEqual(client.lookup_apn(path, "25001"), "internet.example")
            path.write_text('<apns><apn mcc="250" mnc="01" apn="a" type="default"/>'
                            '<apn mcc="250" mnc="01" apn="b" type="default"/></apns>')
            with self.assertRaises(client.ModemError):
                client.lookup_apn(path, "25001")

    def test_operator_format_restored_on_error(self):
        calls = []

        class Modem:
            def command(self, command, prefix):
                calls.append(command)
                if command == "AT+COPS?":
                    return ['0,0,"name"'] if len(calls) == 1 else ['0,0,"name"']
                return []

        with self.assertRaises(client.ModemError):
            client.numeric_operator(Modem())
        self.assertEqual(calls[-1], "AT+COPS=3,0")

    def test_auto_apn_refuses_roaming(self):
        calls = []

        class Modem:
            def command(self, command, prefix, *args):
                calls.append(command)
                return {"AT": [], "AT+CPIN?": ["READY"], "AT+CEREG?": ["2,5"],
                        "AT+CGDCONT?": ['1,"IP",""'], "AT+CGACT?": ["1,0"]}[command]

        with self.assertRaises(client.ModemError):
            client.inspect(Modem(), 1, True, True)
        self.assertFalse(any(c.startswith("AT+CGDCONT=") for c in calls))

    def test_auto_apn_configures_then_activates(self):
        calls = []

        class Modem:
            def command(self, command, prefix, *args):
                calls.append(command)
                if command == "AT+CGDCONT?":
                    return ['1,"IP","internet.example"'] if any(
                        c.startswith("AT+CGDCONT=") for c in calls) else ['1,"IP",""']
                if command == "AT+CGACT?":
                    return ["1,1"] if "AT+CGACT=1,1" in calls else ["1,0"]
                return {"AT": [], "AT+CPIN?": ["READY"], "AT+CEREG?": ["2,1"],
                        "AT+COPS?": ['0,2,"25001"'], "AT+CGPADDR=1": ['1,"10.23.4.5"'],
                        'AT+CGDCONT=1,"IP","internet.example"': [],
                        "AT+CGACT=1,1": []}[command]

        with patch.object(client, "lookup_apn", return_value="internet.example"):
            result = client.inspect(Modem(), 1, True, True)
        self.assertTrue(result["active"])
        self.assertEqual(result["addresses"], ["10.23.4.5"])
        self.assertIn("AT+CGACT=1,1", calls)

    def test_mobile_configuration_and_rollback(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args[1:])
            output = "[]"
            if "link" in args and "show" in args:
                output = '[{"flags":[]}]'
            elif "address" in args and "show" in args:
                output = '[{"addr_info":[]}]'
            return SimpleNamespace(returncode=0, stdout=output)

        with patch.object(client.subprocess, "run", side_effect=run):
            rollback = client.configure_interface("ccmni0", ["10.23.4.5", "2001:db8::1"])
            self.assertIn(["-4", "address", "add", "10.23.4.5/32", "dev", "ccmni0", "noprefixroute"], calls)
            self.assertIn(["-6", "rule", "add", "priority", "30990", "oif", "ccmni0", "table", "42010"], calls)
            rollback()
        self.assertEqual(calls[-1], ["link", "set", "dev", "ccmni0", "down"])
        self.assertTrue(any(c[:3] == ["-4", "address", "del"] for c in calls))

    def test_default_fallback_preserves_existing_route(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args[1:])
            output = "[]"
            if "link" in args and "show" in args:
                output = '[{"flags":["UP"]}]'
            elif "address" in args and "show" in args:
                output = '[{"addr_info":[{"local":"10.23.4.5"}]}]'
            elif "main" in args:
                output = '[{"dst":"default","dev":"wlan0","metric":6000}]'
            return SimpleNamespace(returncode=0, stdout=output)

        with patch.object(client.subprocess, "run", side_effect=run):
            undo = client.configure_interface("ccmni0", ["10.23.4.5"], True)
            self.assertIn(["-4", "route", "add", "default", "dev", "ccmni0",
                           "src", "10.23.4.5", "metric", "6100"], calls)
            undo()
        self.assertFalse(any("wlan0" in c for c in calls))
        self.assertFalse(any(c[:3] == ["-4", "address", "del"] for c in calls))

    def test_mobile_configuration_failure_rolls_back(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args[1:])
            if "rule" in args and "add" in args:
                return SimpleNamespace(returncode=1, stdout="")
            output = '[{"flags":[]}]' if "link" in args and "show" in args else "[]"
            return SimpleNamespace(returncode=0, stdout=output)

        with patch.object(client.subprocess, "run", side_effect=run):
            with self.assertRaises(client.ModemError):
                client.configure_interface("ccmni0", ["10.23.4.5"])
        self.assertEqual(calls[-1], ["link", "set", "dev", "ccmni0", "down"])
        self.assertTrue(any(c[:3] == ["-4", "route", "del"] for c in calls))

    def test_mobile_configuration_rejects_collision(self):
        calls = []

        def run(args, **kwargs):
            calls.append(args[1:])
            if "rule" in args:
                return SimpleNamespace(returncode=0, stdout='[{"priority":30990}]')
            output = '[{"flags":[]}]' if "link" in args else "[]"
            return SimpleNamespace(returncode=0, stdout=output)

        with patch.object(client.subprocess, "run", side_effect=run):
            with self.assertRaises(client.ModemError):
                client.configure_interface("ccmni0", ["10.23.4.5"])
        self.assertFalse(any("add" in c or "set" in c for c in calls))

    def test_wrong_interface_address(self):
        response = SimpleNamespace(returncode=0, stdout='[{"addr_info":[{"local":"192.0.2.1"}]}]')
        with patch.object(client.subprocess, "run", return_value=response):
            with self.assertRaises(client.ModemError):
                client.verify_network("ccmni0", ["10.23.4.5"])


if __name__ == "__main__":
    unittest.main()
