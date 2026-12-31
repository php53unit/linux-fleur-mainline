#!/usr/bin/env python3
"""Проверка сценариев регистрации и PDP без обращения к модему."""
import importlib.util
import json
from types import SimpleNamespace
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("lte_at", Path(__file__).with_name("lte-at.py"))
lte = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lte)


class FakeModem:
    def __init__(self, registration=1, active=False, apn=True, sim="READY"):
        self.registration = registration
        self.active = active
        self.apn = "test" if apn else ""
        self.sim = sim
        self.commands = []

    def command(self, command, prefix, timeout=15):
        self.commands.append(command)
        if command == "AT":
            return []
        if command == "AT+CPIN?":
            return [self.sim]
        if command == "AT+CEREG?":
            return [f"2,{self.registration}"]
        if command == "AT+CGDCONT?":
            return [f'1,"IP","{self.apn}"']
        if command == 'AT+CGDCONT=1,"IP","example"':
            self.apn = "example"
            return []
        if command == "AT+CGACT?":
            return [f"1,{int(self.active)}"]
        if command == "AT+CGACT=1,1":
            self.active = True
            return []
        if command == "AT+CGPADDR=1":
            return ['1,"192.0.2.5"']
        raise AssertionError(command)


class TestPdp(unittest.TestCase):
    def test_inspect_does_not_activate(self):
        modem = FakeModem()
        result = lte.inspect(modem, 1, False)
        self.assertFalse(result["active"])
        self.assertNotIn("AT+CGACT=1,1", modem.commands)

    def test_activate_existing_context(self):
        modem = FakeModem(registration=5)
        result = lte.inspect(modem, 1, True)
        self.assertTrue(result["registered"])
        self.assertTrue(result["active"])
        self.assertEqual(result["addresses"], ["192.0.2.5"])

    def test_no_activation_without_registration_sim_or_apn(self):
        for settings in ({"registration": 0}, {"sim": "SIM PIN"}, {"apn": False}):
            with self.subTest(settings=settings):
                modem = FakeModem(**settings)
                with self.assertRaises(lte.ModemError):
                    lte.inspect(modem, 1, True)
                self.assertNotIn("AT+CGACT=1,1", modem.commands)

    def test_configure_empty_apn(self):
        modem = FakeModem(apn=False)
        self.assertTrue(lte.inspect(modem, 1, True, "example")["active"])
        self.assertEqual(modem.apn, "example")

    def test_preserve_existing_apn(self):
        modem = FakeModem()
        with self.assertRaises(lte.ModemError):
            lte.inspect(modem, 1, True, "example")
        self.assertEqual(modem.apn, "test")
        self.assertNotIn("AT+CGACT=1,1", modem.commands)

    def test_active_context_is_not_reactivated(self):
        modem = FakeModem(active=True)
        self.assertTrue(lte.inspect(modem, 1, True)["active"])
        self.assertNotIn("AT+CGACT=1,1", modem.commands)


class FakeIp:
    def __init__(self, fail=None, occupied=False):
        self.commands = []
        self.fail = fail
        self.occupied = occupied
        self.changes = 0

    def __call__(self, args):
        self.commands.append(args)
        if args[1] == "-j":
            tail = args[2:]
            if "link" in tail:
                data = [{"link_type": "none", "flags": []}]
            elif "address" in tail:
                data = []
            elif "rule" in tail:
                data = [{"table": 1200}] if self.occupied else []
            else:
                data = []
            return SimpleNamespace(returncode=0, stdout=json.dumps(data))
        self.changes += 1
        return SimpleNamespace(returncode=int(self.changes == self.fail))


class TestNetwork(unittest.TestCase):
    def test_separate_table(self):
        ip = FakeIp()
        result = lte.configure_network("ccmni0", ["192.0.2.5"], 1200, ip)
        self.assertEqual(result["table"], 1200)
        self.assertIn(["ip", "-4", "route", "add", "default", "dev", "ccmni0",
                       "src", "192.0.2.5", "table", "1200"], ip.commands)

    def test_occupied_table(self):
        ip = FakeIp(occupied=True)
        with self.assertRaises(lte.ModemError):
            lte.configure_network("ccmni0", ["192.0.2.5"], 1200, ip)
        self.assertEqual(ip.changes, 0)

    def test_rollback_each_failure(self):
        for step in range(1, 6):
            with self.subTest(step=step):
                ip = FakeIp(fail=step)
                with self.assertRaises(lte.ModemError):
                    lte.configure_network("ccmni0", ["192.0.2.5"], 1200, ip)
                undo = ip.commands[-(step - 1):] if step > 1 else []
                self.assertEqual(len(undo), step - 1)
                if undo:
                    self.assertEqual(undo[-1], ["ip", "link", "set", "dev", "ccmni0", "down"])

    def test_reject_ambiguous_address(self):
        with self.assertRaises(lte.ModemError):
            lte.configure_network("ccmni0", ["192.0.2.5", "192.0.2.6"], 1200, FakeIp())


if __name__ == "__main__":
    unittest.main()
