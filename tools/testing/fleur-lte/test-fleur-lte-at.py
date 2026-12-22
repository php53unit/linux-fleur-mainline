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

    def test_wrong_interface_address(self):
        response = SimpleNamespace(returncode=0, stdout='[{"addr_info":[{"local":"192.0.2.1"}]}]')
        with patch.object(client.subprocess, "run", return_value=response):
            with self.assertRaises(client.ModemError):
                client.verify_network("ccmni0", ["10.23.4.5"])


if __name__ == "__main__":
    unittest.main()
