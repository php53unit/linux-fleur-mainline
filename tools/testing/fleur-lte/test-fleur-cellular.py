#!/usr/bin/env python3
"""Автономные проверки AT, сетевого профиля и отдельной тестовой шины."""
from concurrent.futures import ThreadPoolExecutor
import os
from types import SimpleNamespace
from unittest.mock import patch
import subprocess
import threading
import unittest

from gi.repository import Gio, GLib

import fleur_cellular as cell
import fleur_mm as mm
from fleur_slots import SlotRadio

PROFILE = {"profile-id": -1, "apn": cell.APN, "allow-roaming": False, "ip-type": 1}
ADDRESS = "10.23.4.5"


class Model:
    def __init__(self):
        self.commands = []
        self.reg = 1
        self.active = False
        self.pin = "READY"
        self.apn = cell.APN
        self.reported = ADDRESS
        self.power = True
        self.rssi = 13
        self.act = "7"
        self.operator = "Test"
        self.packet_reg = 1
        self.apn_readback = "internet"
        self.cmee = "0"

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        if command == "AT+CMEE?":
            return [self.cmee]
        if command in ("AT+CMEE=0", "AT+CMEE=1", "AT+CMEE=2"):
            self.cmee = command[-1]
            return []
        if command == 'AT+CGDCONT=0,"IP","internet"':
            self.apn = self.apn_readback
            return []
        if command == f'AT+EAPNACT=1,"{self.apn}","default",0':
            self.active = True
            return []
        if command == "AT+EAPNACT=0,0,1":
            self.active = False
            return []
        if command in ("AT+CFUN=1", "AT+CFUN=0"):
            self.power = command.endswith("1")
            return []
        return {
            "AT": [], "AT+EDALLOW=1": [],
            "AT+CFUN?": [str(int(self.power))], "AT+CPIN?": [self.pin],
            "AT+CEREG?": [f"0,{self.reg}"], "AT+CGATT?": ["1"],
            "AT+CSQ": [f"{self.rssi},99"], "AT+COPS?": [f'0,0,"{self.operator}",{self.act}'],
            "AT+CGREG?": [f"0,{self.packet_reg}"],
            "AT+CGACT?": [f"0,{int(self.active)}", "1,0"],
            "AT+CGDCONT?": [] if self.apn is None else [f'0,"IPV4V6","{self.apn}"'],
            "AT+CGPADDR=0": ["0," + ADDRESS],
            'AT+EPDN=0,"ran"': ['0,"ran",1'],
            'AT+EPDN=0,"addr"': ['0,"addr",1,' + self.reported],
            "AT+CGCONTRDP=0": [f"0,5,{self.apn},,,10.23.4.1"],
        }[command]



class DualModel(Model):
    def __init__(self):
        super().__init__()
        self.mask = self.channel = 1
        self.fail_after_switch = False
        self.secondary_busy = False
        self.permission = None
        self.permission_log = []

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        if command == "AT+ESUO?":
            return [f"{self.channel + 3},4"]
        if command in ("AT+EDALLOW=1", "AT+EDALLOW=0"):
            self.permission_log.append((self.channel, int(command[-1])))
            if command.endswith("=0"):
                if self.channel != self.permission or self.channel == self.mask:
                    raise AssertionError("wrong peer")
                self.permission = None
            elif self.permission not in (None, self.channel):
                if self.cmee != "1":
                    raise cell.ATError("модем отклонил AT+EDALLOW")
                raise cell.ATError("модем отклонил AT+EDALLOW", 4117, "CME")
            else:
                self.permission = self.channel
            return []
        if command.startswith("AT+ESUO="):
            self.channel = int(command[-1]) - 3
            return []
        if command.startswith("AT+EFUN="):
            self.mask = int(command[-1])
            return []
        if command == "AT+EFUN?":
            return [str(self.mask)]
        if command == "AT+CFUN?":
            if self.mask == 2 and self.fail_after_switch:
                return ["1"]
            return ["1" if self.channel == self.mask else "4"]
        if command == "AT+CGACT?" and self.channel == 2 and self.secondary_busy:
            return ["0,1"]
        self.commands.pop()
        return super().command(command, prefix, timeout)


class TestSlots(unittest.TestCase):
    def setUp(self):
        self.model = DualModel()
        self.model.operator = "25002"
        self.radio = SlotRadio(self.model, lambda: True, lambda seconds: None)
        self.enterContext(patch.object(cell, "_MANUAL", b"\0fleur-ccci-test-%d" % os.getpid()))
        self.enterContext(patch.object(cell.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid())))

    def test_roundtrip_no_data(self):
        for target in (2, 1):
            state = self.radio.select(target)
            self.assertEqual((state.slot, self.model.channel, self.model.mask), (target,) * 3)
            modem = mm.properties(state)[mm.MODEM][mm.M]
            self.assertEqual(modem["PrimarySimSlot"].unpack(), target)
            self.assertEqual(modem["SimSlots"].unpack()[target - 1], mm.SIMS[target - 1])
            if target == 2:
                with self.assertRaises(cell.Unavailable):
                    self.radio.connect(PROFILE)
        self.assertFalse(any("EAPNACT" in c or "EDALLOW" in c for c in self.model.commands))

    def test_manual_second_sim(self):
        self.radio.select(2)
        options = dict(PROFILE, apn="internet")
        with self.assertRaises(cell.Unavailable):
            self.radio.connect(options)
        self.assertFalse(any("EAPNACT" in cmd for cmd in self.model.commands))
        self.model.apn = "internet"
        with cell.manual_request(2):
            result = self.radio.connect(options)
        self.assertEqual((result.slot, result.number), (2, 11))
        props = mm.properties(result)[mm.BEARER][mm.B]["Properties"].unpack()
        self.assertEqual(props["apn"], "internet")
        self.assertIn('AT+EAPNACT=1,"internet","default",0', self.model.commands)
        self.assertEqual(self.radio.disconnect().number, 8)
        self.radio.select(1)
        with self.assertRaises(cell.Unavailable):
            self.radio.connect(options)

    def test_conflict_both_directions(self):
        # После отключения PDN право остаётся у прежней карты.
        for slot in (1, 2, 1):
            self.radio.select(slot)
            self.model.apn = cell.APNS[slot]
            self.model.operator = "25002" if slot == 2 else "25001"
            self.model.commands.clear()
            self.model.permission_log.clear()
            peer = 3 - slot
            conflict = self.model.permission == peer
            with cell.manual_request(slot):
                state = self.radio.connect(dict(PROFILE, apn=self.model.apn))
                self.assertFalse(cell.consume_request(slot))
            self.assertTrue(state.ip)
            self.assertEqual((self.model.channel, self.model.mask, state.slot), (slot,) * 3)
            self.assertEqual(self.model.permission_log,
                             [(slot, 1), (peer, 0), (slot, 1)] if conflict else [(slot, 1)])
            cmds = self.model.commands
            self.assertEqual([c for c in cmds if c.startswith("AT+ESUO=")],
                             [f"AT+ESUO={peer + 3}", f"AT+ESUO={slot + 3}"] if conflict else [])
            self.assertEqual(sum(c.startswith("AT+EAPNACT=1") for c in cmds), 1)
            self.assertFalse(any(c.startswith(("AT+EFUN=", "AT+CFUN=", "AT+CGDCONT=", "AT+EDALLOW?"))
                                 for c in cmds))
            self.assertEqual(self.model.cmee, "0")
            self.radio.disconnect()

    def test_wrong_slot_or_missing_click_never_recovers(self):
        for slot in (1, 2):
            self.radio.select(slot)
            self.model.apn = cell.APNS[slot]
            self.model.permission = 3 - slot
            with cell.manual_request(3 - slot), self.assertRaisesRegex(cell.Unavailable, "manual"):
                self.radio.connect(dict(PROFILE, apn=self.model.apn))
            self.assertFalse(self.model.permission_log)

    def test_only_cme_4117_on_allow_can_touch_peer(self):
        original = self.model.command
        for cmd, family, code in (("AT+EDALLOW=1", "CMS", 4117), ("AT+EDALLOW=1", "CME", 57),
                                  ("AT+CMEE=1", "CME", 4117), ("AT+CMEE=0", "CME", 4117)):
            def reject(command, *args, **kwargs):
                if command == cmd:
                    raise cell.ATError("модем отклонил " + cmd.split("=")[0], code, family)
                return original(command, *args, **kwargs)
            with self.subTest(cmd=cmd, family=family, code=code), cell.manual_request(1), \
                    patch.object(self.model, "command", side_effect=reject), self.assertRaises(cell.ATError):
                self.radio.connect(PROFILE)
            self.assertFalse(any(c.startswith("AT+ESUO=") for c in self.model.commands))
            self.assertFalse(self.model.active)

    def test_conflict_with_occupied_peer_or_link(self):
        self.model.permission = 2
        for busy in ("peer", "link"):
            self.model.secondary_busy = busy == "peer"
            self.radio.idle = lambda: busy != "link"
            with cell.manual_request(1), self.assertRaises(cell.Unavailable):
                self.radio.connect(PROFILE)
            self.assertEqual(self.model.permission, 2)
            self.assertEqual(self.model.channel, 1)
            self.assertFalse(self.model.active)
            self.assertNotIn("AT+EDALLOW=0", self.model.commands)

    def test_conflict_guards_and_restore(self):
        for fault in ("channel", "standby", "mask", "inactive", "reject", "timeout",
                      "restore", "roaming", "apn", "repeat"):
            with self.subTest(fault=fault):
                model = DualModel()
                model.permission = 2
                radio = SlotRadio(model, lambda: True, lambda _: None)
                original = model.command
                def command(cmd, *args, **kwargs):
                    if model.channel == 2:
                        if fault == "channel" and cmd == "AT+ESUO?":
                            return ["4,4"]
                        if fault == "standby" and cmd == "AT+CFUN?":
                            return ["1"]
                        if fault == "mask" and cmd == "AT+EFUN?":
                            return ["2"]
                        if fault == "inactive" and cmd == "AT+CGACT?":
                            return []
                        if cmd == "AT+EDALLOW=0":
                            if fault == "timeout":
                                model.commands.append(cmd)
                                raise cell.ATError("тайм-аут ответа AT+EDALLOW")
                            if fault == "reject":
                                raise cell.ATError("модем отклонил AT+EDALLOW")
                            if fault == "repeat":
                                model.permission_log.append((2, 0))
                                return []
                        if cmd == "AT+ESUO=4":
                            if fault == "restore":
                                return []
                            if fault == "roaming":
                                model.reg = 5
                            if fault == "apn":
                                model.apn = "ims"
                    return original(cmd, *args, **kwargs)
                with patch.object(model, "command", side_effect=command), cell.manual_request(1), \
                        self.assertRaises((cell.Unavailable, cell.ATError)):
                    radio.connect(PROFILE)
                self.assertEqual(radio.desynced, fault in ("restore", "timeout"))
                if fault == "timeout":
                    self.assertEqual(model.commands[-1], "AT+EDALLOW=0")
                if not radio.desynced:
                    self.assertEqual(model.channel, 1)
                self.assertEqual(model.mask, 1)
                if fault in ("channel", "standby", "mask", "inactive", "reject"):
                    self.assertEqual(model.permission, 2)
                self.assertEqual(model.permission_log.count((1, 1)), 2 if fault == "repeat" else 1)
                self.assertLessEqual(model.permission_log.count((2, 0)), 1)
                self.assertFalse(model.active)

    def test_sim2_edallow_rejection(self):
        self.radio.select(2)
        self.model.apn = "internet"
        original = self.model.command
        def command(cmd, *args, **kwargs):
            if cmd == "AT+EDALLOW=1":
                raise cell.ATError("модем отклонил AT+EDALLOW")
            return original(cmd, *args, **kwargs)
        with patch.object(self.model, "command", side_effect=command), cell.manual_request(2):
            with self.assertRaises(cell.ATError):
                self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertFalse(any(c.startswith("AT+EAPNACT=1") for c in self.model.commands))

    def test_sim2_edallow_timeout_never_activates(self):
        self.radio.select(2)
        self.model.apn = "internet"
        original = self.model.command
        def command(cmd, *args, **kwargs):
            if cmd == "AT+EDALLOW=1":
                raise cell.ATError("тайм-аут ответа AT+EDALLOW")
            return original(cmd, *args, **kwargs)
        with patch.object(self.model, "command", side_effect=command), cell.manual_request(2):
            with self.assertRaises(cell.ATError):
                self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertTrue(self.radio.desynced)
        self.assertEqual(self.model.cmee, "1")
        self.assertFalse(any(c.startswith("AT+EAPNACT=1") for c in self.model.commands))

    def test_manual_gate(self):
        for slot in (1, 2):
            self.assertFalse(cell.consume_request(slot))
            with cell.manual_request(slot):
                self.assertFalse(cell.consume_request(3 - slot))
                self.assertTrue(cell.consume_request(slot))
                self.assertFalse(cell.consume_request(slot))
            self.assertFalse(cell.consume_request(slot))
            with cell.manual_request(slot), patch.object(cell.pwd, "getpwnam",
                                                          return_value=SimpleNamespace(pw_uid=os.getuid()+1)):
                self.assertFalse(cell.consume_request(slot))

    def test_create_only_on_tap_and_confirm(self):
        self.radio.select(2)
        profile = dict(PROFILE, apn="internet")
        define = 'AT+CGDCONT=0,"IP","internet"'
        for act, flag in (("2", 32), ("4", 64), ("5", 128), ("6", 256), ("7", 16384)):
            with self.subTest(act=act):
                self.model.act = act
                self.model.apn = None
                self.model.commands.clear()
                state = self.radio.snapshot()
                self.assertEqual(mm.properties(state)[mm.MODEM][mm.M]["AccessTechnologies"].unpack(), flag)
                with self.assertRaisesRegex(cell.Unavailable, "manual"):
                    self.radio.connect(profile)
                self.assertNotIn(define, self.model.commands)
                self.assertNotIn("AT+EDALLOW=1", self.model.commands)
                with cell.manual_request(2):
                    self.assertEqual(self.radio.connect(profile).number, 11)
                cmds = self.model.commands
                self.assertEqual(cmds.count(define), 1)
                check = cmds.index("AT+CGDCONT?", cmds.index(define) + 1)
                self.assertLess(check, cmds.index("AT+EDALLOW=1"))
                self.assertEqual(self.radio.disconnect().number, 8)

    def test_3g_checks_packet_registration(self):
        self.radio.select(2)
        self.model.act, self.model.reg, self.model.apn = "2", 4, None
        self.assertTrue(self.radio.snapshot().home_data)
        self.model.reg = 1
        for value in (0, 2, 3, 4, 5):
            self.model.packet_reg = value
            with cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertIsNone(self.model.apn)
        self.assertNotIn("AT+EDALLOW=1", self.model.commands)

    def test_preserve_foreign_or_ambiguous_definition(self):
        self.radio.select(2)
        self.model.act = "2"
        for rows in (['0,"IP","ims"'], ['0,"IP",""'], ['0,"IPV6","internet"'],
                     ['0,"IP","internet"', '0,"IP","ims"'], ['0,"IP"'], ['00,"IP","ims"']):
            original = self.model.command
            with patch.object(self.model, "command", side_effect=lambda cmd,*args,**kw:
                              rows if cmd == "AT+CGDCONT?" else original(cmd,*args,**kw)), \
                    cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertFalse(any(c.startswith("AT+CGDCONT=") or c == "AT+EDALLOW=1"
                             for c in self.model.commands))

    def test_reject_invalid_sim2_and_readback(self):
        self.radio.select(2)
        self.model.apn = None
        for key, value in (("act", "0"), ("act", "3"), ("operator", "25001"), ("reg", 5),
                           ("pin", "SIM PIN"), ("active", True)):
            with patch.object(self.model, key, value), cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(dict(PROFILE, apn="internet"))
            self.assertIsNone(self.model.apn)
        self.model.apn_readback = "ims"
        with cell.manual_request(2), self.assertRaises(cell.Unavailable):
            self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertNotIn("AT+EDALLOW=1", self.model.commands)
        self.assertFalse(self.model.active)

    def test_block_occupied_channel(self):
        self.model.secondary_busy = True
        with self.assertRaises(cell.Unavailable):
            self.radio.select(2)
        self.assertEqual((self.model.mask, self.model.channel), (1, 1))
        self.assertNotIn("AT+EFUN=2", self.model.commands)

    def test_block_invalid_and_connected(self):
        for slot in (0, 3):
            with self.assertRaises(cell.Unavailable):
                self.radio.select(slot)
        self.radio.idle = lambda: False
        with self.assertRaises(cell.Unavailable):
            self.radio.select(2)
        self.assertNotIn("AT+ESUO=5", self.model.commands)

    def test_failed_readback_rolls_back(self):
        self.model.fail_after_switch = True
        with self.assertRaises(cell.Unavailable):
            self.radio.select(2)
        self.assertEqual((self.model.mask, self.model.channel, self.radio.slot), (1, 1, 1))
        self.assertIn("AT+EFUN=1", self.model.commands)

    def test_selection_is_not_readiness(self):
        self.model.pin = "SIM PIN"
        self.model.reg = 4
        state = self.radio.select(2)
        modem = mm.properties(state)[mm.MODEM][mm.M]
        self.assertEqual(modem["PrimarySimSlot"].unpack(), 2)
        self.assertEqual(modem["Sim"].unpack(), "/")
        self.assertEqual(modem["SimSlots"].unpack(), ["/", "/"])
        self.assertNotEqual(state.number, 8)


class TestCell(unittest.TestCase):
    def setUp(self):
        self.model = Model()
        self.radio = cell.Radio(self.model)
        # Проверки реального одноразового сокета для обеих SIM выполняет TestSlots.
        self.enterContext(patch.object(cell, "consume_request", return_value=True))

    def test_home(self):
        state = self.radio.snapshot()
        self.assertEqual((state.number, state.operator, state.quality), (8, "Test", (42, True)))
        self.model.rssi = 99
        self.assertEqual(self.radio.snapshot().quality, (0, False))

    def test_missing_cops_technology(self):
        def read(cmd):
            return {"AT+CFUN?": ["1"], "AT+CPIN?": ["READY"],
                    "AT+CEREG?": ["2", "1", "", "", "7"],
                    "AT+COPS?": ["0", "0", "25002"], "AT+CGATT?": ["1"]}.get(cmd, [])
        self.radio.read = read
        self.assertTrue(self.radio.snapshot().lte)
        self.radio.read = lambda cmd: read(cmd) + ["2"] if cmd == "AT+COPS?" else read(cmd)
        self.assertFalse(self.radio.snapshot().lte)

    def test_reject(self):
        for options in ({"allow-roaming": True}, {"ip-type": 2}, {"apn": "other"},
                        {"profile-id": 2}, {"unexpected": True}):
            with self.assertRaises(cell.Unavailable):
                self.radio.connect({**PROFILE, **options})
        self.assertFalse(self.model.commands)

    def test_no_roaming_locked_sim_or_foreign_context(self):
        for key, value in (("reg", 5), ("pin", "SIM PIN"), ("active", True), ("apn", "ims")):
            model = Model()
            setattr(model, key, value)
            radio = cell.Radio(model)
            with self.assertRaises(cell.Unavailable):
                radio.connect(PROFILE)
            radio.disconnect()
            self.assertFalse(any("EAPNACT" in c or "EDALLOW" in c for c in model.commands))

    def test_cmee_scoped_to_data_permission(self):
        for mode in ("0", "1", "2"):
            with self.subTest(mode=mode):
                self.model.cmee = mode
                self.model.commands.clear()
                self.radio.allow_data()
                self.assertEqual(self.model.cmee, mode)
                expected = ["AT+CMEE?", "AT+EDALLOW=1"]
                if mode != "1":
                    expected[1:1] = ["AT+CMEE=1", "AT+CMEE?"]
                    expected += ["AT+CMEE=" + mode, "AT+CMEE?"]
                self.assertEqual(self.model.commands, expected)

    def test_cmee_preserves_original_error(self):
        original = self.model.command
        def reject(cmd, *args, **kwargs):
            if cmd == "AT+EDALLOW=1":
                self.assertEqual(self.model.cmee, "1")
                raise cell.ATError("модем отклонил AT+EDALLOW", 4117, "CME")
            return original(cmd, *args, **kwargs)
        with patch.object(self.model, "command", side_effect=reject), self.assertRaises(cell.ATError) as ctx:
            self.radio.connect(PROFILE)
        self.assertEqual((ctx.exception.family, ctx.exception.code), ("CME", 4117))
        self.assertEqual(self.model.cmee, "0")
        self.assertFalse(self.model.active)

    def test_failed_cmee_restore_blocks_activation(self):
        original = self.model.command
        def restore_fails(cmd, *args, **kwargs):
            if cmd == "AT+CMEE=0":
                return []
            return original(cmd, *args, **kwargs)
        with patch.object(self.model, "command", side_effect=restore_fails), self.assertRaisesRegex(
                cell.Unavailable, "CMEE restore"):
            self.radio.connect(PROFILE)
        self.assertFalse(self.model.active)

    def test_cmee_unknown_or_unconfirmed(self):
        for mode in ("?", "0"):
            self.model.cmee = mode
            original = self.model.command
            def command(cmd, *args, **kwargs):
                if cmd == "AT+CMEE=1":
                    return []
                return original(cmd, *args, **kwargs)
            with patch.object(self.model, "command", side_effect=command), self.assertRaises(cell.Unavailable):
                self.radio.connect(PROFILE)
            self.assertNotIn("AT+EDALLOW=1", self.model.commands)
            self.assertFalse(self.model.active)

    def test_connected(self):
        state = self.radio.connect(PROFILE)
        self.assertEqual((state.number, state.ip), (11, (ADDRESS, "10.23.4.1")))
        self.assertEqual(self.radio.connect(PROFILE), state)
        self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)
        self.assertEqual(self.radio.disconnect().number, 8)
        self.assertFalse(self.model.active)

    def test_adopt_existing_context(self):
        self.model.active = True
        state = self.radio.adopt()
        self.assertTrue(state.ip)
        self.assertTrue(self.radio.owns_context)
        self.assertFalse(any("EAPNACT" in c for c in self.model.commands))

    def test_adopt_rejects_foreign_apn(self):
        self.model.active = True
        self.model.apn = "other"
        with self.assertRaises(cell.Unavailable):
            self.radio.adopt()
        self.assertFalse(self.radio.owns_context)

    def test_inconsistent_address_rolls_back(self):
        self.model.reported = "10.23.4.6"
        with self.assertRaises(ValueError):
            self.radio.connect(PROFILE)
        self.assertFalse(self.model.active)

    def test_timeout_never_retries(self):
        def fail(*args, **kwargs):
            raise cell.ATError("тайм-аут ответа AT")
        self.model.command = fail
        with self.assertRaises(cell.ATError):
            self.radio.snapshot()
        with self.assertRaises(cell.Unavailable):
            self.radio.snapshot()

    def test_lost_bearer_and_disable(self):
        self.radio.connect(PROFILE)
        self.model.active = False
        self.assertEqual(self.radio.snapshot().number, 8)
        self.assertEqual(self.radio.enable(False).number, 3)
        self.assertEqual(self.radio.enable(True).number, 8)

    def test_power_off_needs_unambiguous_idle(self):
        for rows in ([], ["1,0"], ["0,0", "0,0"], ["0,0", "1,1"], ["0,0", "x,0"]):
            with self.subTest(rows=rows):
                model = Model()
                original = model.command
                model.command = lambda cmd, *a, **kw: (
                    rows if cmd == "AT+CGACT?" else original(cmd, *a, **kw))
                with self.assertRaises(cell.Unavailable):
                    cell.Radio(model).enable(False)
                self.assertTrue(model.power)
                self.assertNotIn("AT+CFUN=0", model.commands)

    def test_private_bus(self):
        # На отдельной шине проверяем типы D-Bus и владельца имени NetworkManager.
        flags = (Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                 Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION)
        with subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                              stdout=subprocess.PIPE, text=True) as daemon:
            try:
                address = daemon.stdout.readline().strip()
                server, client = [Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
                                  for _ in range(2)]
                with ThreadPoolExecutor(max_workers=1) as pool:
                    bridge = mm.Bridge(server, self.radio, pool, lambda: True)
                    thread = threading.Thread(target=bridge.run, daemon=True)
                    thread.start()
                    try:
                        def call(path, iface, method, args=None):
                            return client.call_sync(server.get_unique_name(), path, iface, method,
                                                    args, None, 0, 4000, None).unpack()
                        objs, = call(mm.ROOT, mm.OM, "GetManagedObjects")
                        self.assertEqual(objs[mm.MODEM][mm.M]["State"], 8)
                        self.assertEqual(objs[mm.MODEM][mm.G]["Pco"], [])
                        args = mm.V("(a{sv})", ({"apn": mm.V("s", cell.APN),
                                               "ip-type": mm.V("u", 1),
                                               "profile-id": mm.V("i", -1),
                                               "allow-roaming": mm.V("b", False)},))
                        with self.assertRaisesRegex(GLib.Error, "Unauthorized"):
                            call(mm.MODEM, mm.S, "Connect", args)
                        with self.assertRaisesRegex(GLib.Error, "Unauthorized"):
                            call(mm.MODEM, mm.M, "SetPrimarySimSlot", mm.V("(u)", (2,)))
                        client.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                         "org.freedesktop.DBus", "RequestName",
                                         mm.V("(su)", (mm.NM, 4)), None, 0, 3000, None)
                        # Нажатие во время опроса не должно теряться с ошибкой InProgress.
                        started, resume = threading.Event(), threading.Event()

                        def polling():
                            started.set()
                            if not resume.wait(3):
                                raise RuntimeError("poll timeout")
                            return self.radio.snapshot()

                        GLib.idle_add(bridge.submit, polling)
                        self.assertTrue(started.wait(2))

                        def release_poll():
                            if bridge.pending is None:
                                return not resume.is_set()
                            resume.set()
                            return False

                        GLib.timeout_add(10, release_poll)
                        try:
                            self.assertEqual(call(mm.MODEM, mm.S, "Connect", args), (mm.BEARER,))
                            self.assertTrue(resume.is_set())
                        finally:
                            resume.set()
                        props, = call(mm.BEARER, mm.PROP, "GetAll", mm.V("(s)", (mm.B,)))
                        self.assertEqual(props["Ip4Config"]["address"], ADDRESS)
                        call(mm.MODEM, mm.S, "Disconnect", mm.V("(o)", ("/",)))
                        self.assertFalse(self.model.active)
                    finally:
                        GLib.idle_add(bridge.stop)
                        thread.join(4)
                        server.close_sync()
                        client.close_sync()
            finally:
                daemon.terminate()


if __name__ == "__main__":
    unittest.main()
