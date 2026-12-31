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
    if_id = 5

    def confirmed_query(self, command, prefix, timeout=4):
        return self.command(command, prefix, timeout)

    def pdn_interface(self, cid):
        self.commands.append(f'AT+EPDN={cid},"ifst",4')
        rows = self.command("AT+CGACT?", "+CGACT:")
        return self.if_id, [cell.at["fields"](s) for s in rows]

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
        self.voice_reg = 1
        self.attached = "1"
        self.attach_reply = (1, "1")
        self.apn_readback = "internet"
        self.cmee = "0"

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        if command.startswith(("AT+CGATT=", "AT+EGTYPE=")):
            raise AssertionError("unexpected forced attach")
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
            "AT+CEREG?": [f"0,{self.reg}"], "AT+CGATT?": [self.attached],
            "AT+CREG?": [f"0,{self.voice_reg}"],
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
                if self.channel == 2 and self.attached == "0":
                    self.packet_reg, self.attached = self.attach_reply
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
            return ["1" if self.mask & self.channel else "4"]
        if command == "AT+CGACT?" and self.channel == 2 and self.secondary_busy:
            return ["0,1"]
        self.commands.pop()
        return super().command(command, prefix, timeout)


class SecondCidModel(DualModel):
    if_id = 2

    def __init__(self):
        super().__init__()
        self.channel, self.mask = 2, 3
        self.apn, self.operator, self.act = "internet", "25002", "2"
        self.extra_cid = False
        self.second_apn = "internet"

    def command(self, command, prefix, timeout=10):
        overrides = {
            "AT+CGACT?": [f"0,{int(self.extra_cid)}", f"1,{int(self.active)}"],
            "AT+CGDCONT?": ['0,"IP","internet"', f'1,"IP","{self.second_apn}"'],
            'AT+EPDN=1,"ran"': ['1,"ran",1'],
            "AT+CGPADDR=1": [f'1,"{self.reported}"'],
            'AT+EPDN=1,"addr"': [f'1,"addr",1,"{ADDRESS}"'],
            "AT+CGCONTRDP=1": ['1,5,"internet",,,"10.23.4.1"'],
        }
        if command in overrides:
            self.commands.append(command)
            return overrides[command]
        if command == "AT+EAPNACT=0,1,1":
            self.commands.append(command)
            self.active = False
            return []
        return super().command(command, prefix, timeout)


class TestSlots(unittest.TestCase):
    def setUp(self):
        self.model = DualModel()
        self.netdev = self.enterContext(patch.object(cell.Path, "is_dir", return_value=True))
        self.model.operator = "25002"
        self.radio = SlotRadio(self.model, lambda: True, lambda seconds: None)
        self.enterContext(patch.object(cell, "_MANUAL", b"\0fleur-ccci-test-%d" % os.getpid()))
        self.enterContext(patch.object(cell.pwd, "getpwnam", return_value=SimpleNamespace(pw_uid=os.getuid())))

    def lte_sim2(self, active=False):
        self.radio.select(2)
        self.model.apn, self.model.active = "internet", active
        return dict(PROFILE, apn="internet")

    def test_mts_manual_transfer_and_reconnect(self):
        self.model.active, self.model.operator, self.model.if_id = True, "25001", 9
        self.radio.prepare_resume(0)
        self.assertFalse(self.radio.snapshot().ip)
        with self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(PROFILE)
        with cell.manual_request(2), self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(PROFILE)
        self.assertFalse(any("ifst" in cmd for cmd in self.model.commands))
        with cell.manual_request(1):
            state = self.radio.connect(PROFILE)
        self.assertEqual((state.slot, state.cid, state.interface), (1, 0, "ccmni9"))
        self.assertEqual(self.radio.snapshot().interface, "ccmni9")
        self.assertIsNone(self.radio.resume)
        self.assertFalse(any(cmd.startswith(("AT+EAPNACT=", "AT+EDALLOW=", "AT+CGDCONT="))
                             for cmd in self.model.commands))
        for index in (0, 10):
            self.radio.disconnect()
            self.assertIsNone(self.radio.data_port)
            self.model.if_id = index
            with cell.manual_request(1):
                state = self.radio.connect(PROFILE)
            self.assertEqual((state.cid, state.interface), (0, f"ccmni{index}"))
        self.assertEqual(self.model.commands.count('AT+EPDN=0,"ifst",4'), 3)
        self.assertEqual(self.model.commands.count("AT+EAPNACT=0,0,1"), 2)
        self.assertFalse(any(cmd.startswith("AT+EAPNACT=0,9,") for cmd in self.model.commands))

    def test_mts_no_fallback_on_failed_transfer(self):
        self.model.active, self.model.operator = True, "25001"
        with self.assertRaises(cell.Unavailable):
            self.radio.prepare_resume(1)
        for index, exists, rows in ((8, True, ["0,1"]), (21, True, ["0,1"]),
                                    (9, False, ["0,1"]), (9, True, ["0,1", "1,1"]),
                                    (9, True, ["0,0", "1,1"])):
            with self.subTest(index=index, exists=exists, rows=rows):
                self.netdev.return_value = exists
                self.radio.prepare_resume(0)
                reply = (index, [row.split(",") for row in rows])
                with patch.object(self.model, "pdn_interface", return_value=reply), \
                        cell.manual_request(1), self.assertRaises(cell.Unavailable):
                    self.radio.connect(PROFILE)
                self.assertFalse(self.radio.owns_context)
                self.assertIsNone(self.radio.data_port)
                self.assertIsNone(self.radio.resume)
        self.assertFalse(any("EAPNACT=" in cmd for cmd in self.model.commands))

    def test_mts_handoff_refuses_apn_or_address_change(self):
        self.model.active, self.model.operator = True, "25001"
        for attr, value in (("apn", "internet"), ("reported", "10.23.4.80")):
            self.radio.prepare_resume(0)

            def lookup(cid):
                setattr(self.model, attr, value)
                return 9, [["0", "1"]]
            with self.subTest(attr=attr), patch.object(self.model, attr, getattr(self.model, attr)), \
                    patch.object(self.model, "pdn_interface", side_effect=lookup), \
                    cell.manual_request(1), self.assertRaises((cell.Unavailable, ValueError)):
                self.radio.connect(PROFILE)
            self.assertFalse(self.radio.owns_context)
            self.assertIsNone(self.radio.data_port)
        self.assertFalse(any("EAPNACT=" in cmd for cmd in self.model.commands))

    def test_mts_resume_bound_to_original_slot(self):
        self.model.active, self.model.operator = True, "25001"
        self.radio.prepare_resume(0)
        self.model.channel = self.model.mask = self.radio.slot = 2
        self.model.operator, self.model.apn = "25002", "internet"
        with cell.manual_request(2), self.assertRaisesRegex(cell.Unavailable, "CID already"):
            self.radio.connect(dict(PROFILE, apn="internet"))
        self.assertFalse(self.radio.owns_context)

    def test_mts_apn_change_prevents_rollback_and_publication(self):
        self.model.operator = "25001"

        def lookup(cid):
            self.model.apn = "ims"
            return 9, [["0", "1"]]

        with patch.object(self.model, "pdn_interface", side_effect=lookup), \
                cell.manual_request(1), self.assertRaisesRegex(cell.Unavailable, "APN mismatch"):
            self.radio.connect(PROFILE)
        self.assertFalse(self.radio.owns_context)
        self.assertFalse(self.radio.snapshot().ip)
        self.assertTrue(self.model.active)
        self.assertFalse(any(c.startswith("AT+EAPNACT=0,") for c in self.model.commands))
        with cell.manual_request(1), self.assertRaisesRegex(cell.Unavailable, "CID already"):
            self.radio.connect(PROFILE)

    def test_mts_missing_port_rolls_back_only_new_session(self):
        self.model.operator, self.model.if_id = "25001", 9
        self.netdev.return_value = False
        with cell.manual_request(1), self.assertRaisesRegex(cell.Unavailable, "missing data port"):
            self.radio.connect(PROFILE)
        self.assertFalse(self.model.active)
        self.assertFalse(self.radio.owns_context)
        self.assertEqual(self.model.commands.count("AT+EAPNACT=0,0,1"), 1)

    def test_lte_cid0_manual_transfer_does_not_reactivate(self):
        options = self.lte_sim2(True)
        self.radio.prepare_resume(0)
        with self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(options)
        self.assertFalse(self.radio.snapshot().ip)
        self.assertFalse(any("ifst" in s for s in self.model.commands))
        with cell.manual_request(2):
            state = self.radio.connect(options)
        self.assertTrue(state.lte)
        self.assertEqual((state.cid, state.interface), (0, "ccmni5"))
        self.assertEqual(self.radio.snapshot().interface, state.interface)
        self.assertEqual(self.model.commands.count('AT+EPDN=0,"ifst",4'), 1)
        self.assertFalse(any(s.startswith(("AT+EDALLOW=", "AT+EAPNACT=", "AT+CGDCONT="))
                             for s in self.model.commands))
        self.radio.disconnect()
        self.assertIn("AT+EAPNACT=0,0,1", self.model.commands)
        self.assertIsNone(self.radio.data_port)

    def test_same_cid_can_get_new_port(self):
        options = self.lte_sim2()
        for index in (5, 6):
            self.model.if_id = index
            with cell.manual_request(2):
                state = self.radio.connect(options)
            self.assertEqual((state.cid, state.interface), (0, f"ccmni{index}"))
            self.radio.disconnect()

    def test_lte_no_fallback_for_unconfirmed_port(self):
        options = self.lte_sim2(True)
        for index, exists, rows in ((8, True, ["0,1"]), (21, True, ["0,1"]),
                                    (-1, True, ["0,1"]), (5, False, ["0,1"]),
                                    (5, True, ["0,0", "1,1"]), (5, True, ["0,1", "1,1"]),
                                    (5, True, ["0,1", "0,1"])):
            with self.subTest(index=index, exists=exists, rows=rows):
                self.netdev.return_value = exists
                self.radio.prepare_resume(0)
                reply = (index, [s.split(",") for s in rows])
                with patch.object(self.model, "pdn_interface", return_value=reply), \
                        cell.manual_request(2), self.assertRaises(cell.Unavailable):
                    self.radio.connect(options)
                self.assertFalse(self.radio.owns_context)
                self.assertFalse(self.radio.snapshot().ip)
                self.assertIsNone(self.radio.resume)
        self.assertFalse(any("EAPNACT" in s for s in self.model.commands))

    def test_lte_timeout_blocks_further_at(self):
        options = self.lte_sim2(True)
        self.radio.prepare_resume(0)
        with patch.object(self.model, "pdn_interface", side_effect=cell.ATError("тайм-аут")), \
                cell.manual_request(2), self.assertRaises(cell.ATError):
            self.radio.connect(options)
        self.assertTrue(self.radio.desynced)
        self.assertFalse(self.radio.owns_context)
        with patch.object(self.model, "command") as send, self.assertRaises(cell.Unavailable):
            self.radio.snapshot()
        send.assert_not_called()

    def test_new_session_uses_real_cid_until_disconnect(self):
        model = SecondCidModel()
        radio = SlotRadio(model, lambda: True, lambda _: None)
        with cell.manual_request(2):
            state = radio.connect(dict(PROFILE, apn="internet"))
        self.assertEqual(state.ip, (ADDRESS, "10.23.4.1"))
        self.assertEqual(radio.owned_cid, 1)
        self.assertEqual(state.interface, "ccmni2")
        self.assertEqual(radio.snapshot().ip, state.ip)
        self.assertEqual(radio.snapshot().interface, "ccmni2")
        self.assertEqual(radio.disconnect().number, 8)
        self.assertIsNone(radio.snapshot().cid)
        self.assertFalse(radio.owns_context)
        self.assertIn("AT+EAPNACT=0,1,1", model.commands)
        self.assertNotIn("AT+EAPNACT=0,0,1", model.commands)
        self.assertEqual(sum(c.startswith("AT+EAPNACT=1") for c in model.commands), 1)

    def test_handoff_requires_flag_and_tap_without_reactivation(self):
        model = SecondCidModel()
        model.active = True
        radio = SlotRadio(model, lambda: True, lambda _: None)
        options = dict(PROFILE, apn="internet")
        with cell.manual_request(2), self.assertRaises(cell.Unavailable):
            radio.connect(options)
        radio.prepare_resume(1)
        self.assertFalse(radio.snapshot().ip)
        with cell.manual_request(1), self.assertRaisesRegex(cell.Unavailable, "manual"):
            radio.connect(options)
        with cell.manual_request(2):
            accepted = radio.connect(options)
        self.assertTrue(accepted.ip)
        self.assertEqual(accepted.interface, "ccmni2")
        self.assertFalse(any(c.startswith(("AT+EAPNACT=", "AT+EDALLOW=", "AT+CGDCONT="))
                             for c in model.commands))
        self.assertIsNone(radio.resume)
        model.active = False
        self.assertFalse(radio.snapshot().ip)
        model.active = True
        with cell.manual_request(2), self.assertRaises(cell.Unavailable):
            radio.connect(options)

    def test_cid1_rejects_ambiguous_foreign_changed_and_wrong_sim(self):
        options = dict(PROFILE, apn="internet")
        for field, value in (("extra_cid", True), ("second_apn", "ims"),
                             ("reported", "10.23.4.7"), ("operator", "25001")):
            model = SecondCidModel()
            model.active = True
            radio = SlotRadio(model, lambda: True, lambda _: None)
            radio.prepare_resume(1)
            setattr(model, field, value)
            with self.subTest(field=field), cell.manual_request(2), \
                    self.assertRaises((cell.Unavailable, ValueError)):
                radio.connect(options)
            self.assertFalse(radio.owns_context)
            self.assertFalse(any(c.startswith("AT+EAPNACT=") for c in model.commands))
        model.channel = 1
        radio = SlotRadio(model, lambda: True, lambda _: None)
        with self.assertRaises(cell.Unavailable):
            radio.prepare_resume(1)

    def test_cid1_never_disconnects_another_channel(self):
        model = SecondCidModel()
        model.active = True
        radio = SlotRadio(model, lambda: True, lambda _: None)
        radio.prepare_resume(1)
        with cell.manual_request(2):
            radio.connect(dict(PROFILE, apn="internet"))
        model.channel = 1
        with self.assertRaises(cell.Unavailable):
            radio.disconnect()
        self.assertTrue(model.active)

    def connected_sim2(self, cid):
        if cid:
            model = SecondCidModel()
            radio = SlotRadio(model, lambda: True, lambda _: None)
        else:
            self.lte_sim2()
            model, radio = self.model, self.radio
        with cell.manual_request(2):
            radio.connect(dict(PROFILE, apn="internet"))
        model.commands.clear()
        return model, radio

    def reject_disconnect(self, model, *, timeout=False):
        original = model.command

        def command(cmd, *args, **kwargs):
            if cmd.startswith("AT+EAPNACT=0,"):
                model.commands.append(cmd)
                if timeout:
                    raise cell.ATError("тайм-аут ответа AT+EAPNACT")
                raise cell.ATError("модем отклонил AT+EAPNACT")
            return original(cmd, *args, **kwargs)

        return patch.object(model, "command", side_effect=command)

    def test_error_after_close_verifies_twice_without_repeating(self):
        for cid in (0, 1):
            model, radio = self.connected_sim2(cid)
            states = iter((False, True, False, False))
            statuses = []

            def query(cmd, prefix, timeout):
                statuses.append(cmd)
                if cmd == "AT+CGACT?":
                    model.active = next(states)
                return model.command(cmd, prefix, timeout)

            with self.subTest(cid=cid), self.reject_disconnect(model), \
                    patch.object(model, "confirmed_query", side_effect=query), patch.object(cell.time, "sleep"):
                state = radio.disconnect()
            self.assertEqual(statuses, ["AT+ESUO?", "AT+CGACT?"] * 4)
            self.assertEqual((state.number, state.slot, state.ip), (8, 2, ()))
            self.assertFalse(radio.owns_context)
            self.assertIsNone(radio.data_port)
            self.assertFalse(radio.desynced)
            read_only = ("AT+EPDN=", "AT+CGPADDR=", "AT+CGCONTRDP=")
            writes = [c for c in model.commands if "=" in c and not c.startswith(read_only)]
            self.assertEqual(writes, [f"AT+EAPNACT=0,{cid},1"])
            self.assertFalse(mm.properties(state)[mm.MODEM][mm.M]["Bearers"].unpack())
            old = mm.prefs.Preference(True, 2, True)
            self.assertEqual(mm.prefs.updated(old, state, "disconnect"),
                             mm.prefs.Preference(True, 2, False))
            self.assertEqual(radio.snapshot(), state)

    def test_rejected_disconnect_still_active(self):
        model, radio = self.connected_sim2(0)
        with self.reject_disconnect(model), patch.object(cell.time, "sleep"), \
                self.assertRaises(cell.ATError):
            radio.disconnect()
        self.assertEqual(model.commands.count("AT+EAPNACT=0,0,1"), 1)
        self.assertTrue(radio.owns_context)
        self.assertEqual(radio.snapshot().interface, "ccmni5")

    def test_rejected_disconnect_bad_channel_or_context(self):
        for channel, cids in (("4,4", ["0,0", "1,0"]), ("5,4", ["0,0"]),
                              ("5,4", ["0,0", "1,0", "1,1"]), ("5,4", ["0,1", "1,0"])):
            model, radio = self.connected_sim2(1)
            with self.subTest(channel=channel, cids=cids), self.reject_disconnect(model), \
                    patch.object(model, "confirmed_query", side_effect=[[channel], cids]), \
                    self.assertRaises(cell.Unavailable):
                radio.disconnect()
            self.assertEqual(model.commands.count("AT+EAPNACT=0,1,1"), 1)
            self.assertTrue(radio.owns_context)

    def test_disconnect_timeout_stops_without_status_queries(self):
        model, radio = self.connected_sim2(0)
        with self.reject_disconnect(model, timeout=True), \
                patch.object(model, "confirmed_query") as read, self.assertRaises(cell.ATError):
            radio.disconnect()
        read.assert_not_called()
        self.assertEqual(model.commands[-1], "AT+EAPNACT=0,0,1")
        self.assertTrue(radio.desynced)
        self.assertTrue(radio.owns_context)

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

    def detached_3g(self):
        self.radio.select(2)
        self.model.act, self.model.packet_reg, self.model.attached = "2", 0, "0"
        self.model.apn = None
        self.model.commands.clear()
        return dict(PROFILE, apn="internet")

    def test_attach_before_apn_only_on_tap(self):
        options = self.detached_3g()
        state = self.radio.snapshot()
        self.assertFalse(state.home_data)
        self.assertEqual((state.reg, state.registration, state.number), (0, 1, 8))
        network = mm.properties(state)[mm.MODEM][mm.G]
        self.assertEqual(network["PacketServiceState"].unpack(), 1)
        with self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(options)
        self.assertNotIn("AT+EDALLOW=1", self.model.commands)
        with cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
            self.assertFalse(cell.consume_request(2))
        cmds = self.model.commands
        self.assertNotIn("AT+CGATT=1", cmds)
        self.assertEqual(cmds.count("AT+EDALLOW=1"), 1)
        attach = cmds.index("AT+EDALLOW=1")
        apn = cmds.index('AT+CGDCONT=0,"IP","internet"')
        self.assertIn("AT+CREG?", cmds[:attach])
        self.assertEqual(cmds[attach + 1:attach + 3], ["AT+CMEE=0", "AT+CMEE?"])
        for command in ("AT+CGREG?", "AT+CGATT?", "AT+COPS?", "AT+CGACT?"):
            self.assertIn(command, cmds[attach + 1:apn])
        self.assertLess(apn, cmds.index('AT+EAPNACT=1,"internet","default",0'))

    def test_no_attach_when_unsafe(self):
        options = self.detached_3g()
        for key, value in (("voice_reg", 5), ("voice_reg", 0), ("pin", "SIM PIN"),
                           ("packet_reg", 5), ("packet_reg", 2), ("packet_reg", "bad"),
                           ("operator", "25001"), ("act", "7"), ("active", True),
                           ("attached", "unknown")):
            with self.subTest(key=key, value=value), patch.object(self.model, key, value), \
                    cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(options)
        self.assertNotIn("AT+EDALLOW=1", self.model.commands)
        self.assertIsNone(self.model.apn)

    def test_ps_unknown_needs_explicit_status_home_voice_and_tap(self):
        options = self.detached_3g()
        self.model.packet_reg = 4
        for voice in (0, 2, 3, 4, 5):
            with self.subTest(voice=voice), patch.object(self.model, "voice_reg", voice):
                with cell.manual_request(2), self.assertRaises(cell.Unavailable):
                    self.radio.connect(options)
        state = self.radio.snapshot()
        self.assertTrue(state.attachable)
        self.assertFalse(state.home_data)
        self.assertEqual((state.number, state.registration), (8, 4))
        with self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(options)
        with patch.object(cell, "_RESTORE", b"\0fleur-test-restore-%d" % os.getpid()), \
                patch.object(cell.os, "geteuid", return_value=0), cell.restore_request(2):
            with self.assertRaisesRegex(cell.Unavailable, "manual"):
                self.radio.connect(options)
        self.assertFalse(self.model.permission_log)
        self.assertIsNone(self.model.apn)
        with cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
        self.assertEqual(self.model.permission_log, [(2, 1)])

    def test_missing_or_malformed_packet_status_is_not_explicit_unknown(self):
        options = self.detached_3g()
        original = self.model.command
        for rows in ([], ["4"], ["0,"], ["bad,4"], ["0,4", "0,4"], None):
            def command(cmd, *args, **kwargs):
                if cmd == "AT+CGREG?":
                    if rows is None:
                        raise cell.ATError("модем отклонил AT+CGREG?")
                    return rows
                return original(cmd, *args, **kwargs)
            with self.subTest(rows=rows), patch.object(self.model, "command", side_effect=command):
                self.assertEqual(self.radio.snapshot().number, 6)
                with cell.manual_request(2), self.assertRaises(cell.Unavailable):
                    self.radio.connect(options)
        self.assertNotIn("AT+CREG?", self.model.commands)
        self.assertFalse(self.model.permission_log)
        self.assertIsNone(self.model.apn)

    def test_ps_unknown_does_not_authorize_activation(self):
        options = self.detached_3g()
        self.model.packet_reg = 4
        self.model.attach_reply = (4, "0")
        with patch.object(cell.time, "monotonic", side_effect=[0, 16]), \
                cell.manual_request(2), self.assertRaisesRegex(cell.Unavailable, "timed out"):
            self.radio.connect(options)
        self.assertEqual(self.model.permission_log, [(2, 1)])
        self.assertIsNone(self.model.apn)
        self.assertFalse(self.model.active)

    def test_3g_previous_denial_requires_home_voice_and_manual_permission(self):
        options = self.detached_3g()
        self.model.packet_reg = 3
        for voice in (0, 2, 3, 5):
            self.model.voice_reg = voice
            with cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(options)
        self.model.voice_reg = 1
        state = self.radio.snapshot()
        self.assertEqual((state.number, state.registration, state.home_data), (8, 3, False))
        with self.assertRaisesRegex(cell.Unavailable, "manual"):
            self.radio.connect(options)
        self.assertFalse(self.model.permission_log)
        self.model.attach_reply = (3, "0")

        def registered(_):
            self.model.packet_reg, self.model.attached = 1, "1"

        with patch.object(cell.time, "sleep", side_effect=registered), cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
        self.assertEqual(self.model.permission_log, [(2, 1)])

    def test_3g_denial_cannot_activate_a_profile(self):
        for next_reg in (2, 3):
            options = self.detached_3g()
            self.model.packet_reg = 3
            self.model.attach_reply = (next_reg, "0")

            def denied(_):
                self.model.packet_reg = 3

            reason = "denied" if next_reg == 2 else "timed out"
            with cell.manual_request(2), patch.object(cell.time, "sleep", side_effect=denied), \
                    patch.object(cell.time, "monotonic", side_effect=[0, 0, 1, 15]), \
                    self.assertRaisesRegex(cell.Unavailable, reason):
                self.radio.connect(options)
            self.assertIsNone(self.model.apn)
            self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)
            self.assertFalse(self.model.active)

    def test_3g_conflict_with_idle_mts_in_dual_standby(self):
        options = self.detached_3g()
        self.model.mask = 3
        self.model.permission = 1
        with cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
        self.assertEqual(self.model.permission_log, [(2, 1), (1, 0), (2, 1)])
        self.assertEqual((self.model.mask, self.model.channel), (3, 2))
        cmds = self.model.commands
        self.assertFalse(any(c.startswith(("AT+CFUN=", "AT+EFUN=", "AT+CGATT=")) for c in cmds))
        self.assertEqual(sum(c.startswith("AT+EAPNACT=1") for c in cmds), 1)
        self.assertLess(cmds.index("AT+EDALLOW=0"), cmds.index('AT+CGDCONT=0,"IP","internet"'))

    def test_3g_conflict_rechecks_operator_and_apn(self):
        for field, value in (("operator", "25001"), ("apn", "ims"), ("voice_reg", 5)):
            self.model = DualModel()
            self.model.operator = "25002"
            self.radio = SlotRadio(self.model, lambda: True, lambda _: None)
            options = self.detached_3g()
            self.model.mask = 3
            self.model.permission = 1
            original = self.model.command

            def changed(cmd, *args, **kwargs):
                if cmd == "AT+ESUO=5":
                    setattr(self.model, field, value)
                return original(cmd, *args, **kwargs)

            with self.subTest(field=field), patch.object(self.model, "command", side_effect=changed), \
                    cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(options)
            self.assertEqual(self.model.permission_log, [(2, 1), (1, 0)])
            self.assertEqual(self.model.channel, 2)
            self.assertFalse(self.model.active)

    def test_3g_busy_or_foreign_apn_blocks_permission(self):
        options = self.detached_3g()
        for idle, apn in ((False, None), (True, "ims"), (True, "")):
            self.model.apn = apn
            self.radio.idle = lambda: idle
            with cell.manual_request(2), self.assertRaises(cell.Unavailable):
                self.radio.connect(options)
        self.assertFalse(self.model.permission_log)

    def test_3g_wait_can_finish_on_lte_only_on_same_operator(self):
        for target in ("25001", "25002"):
            options = self.detached_3g()
            self.model.attach_reply = (2, "0")

            def switch(_):
                self.model.operator = target
                self.model.act, self.model.reg, self.model.attached = "7", 1, "1"

            with patch.object(cell.time, "sleep", side_effect=switch), cell.manual_request(2):
                if target == "25001":
                    with self.assertRaisesRegex(cell.Unavailable, "operator changed"):
                        self.radio.connect(options)
                    self.assertIsNone(self.model.apn)
                    self.model.operator = "25002"
                else:
                    self.assertTrue(self.radio.connect(options).ip)
            self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)

    def test_attach_waits_for_both_confirmations(self):
        options = self.detached_3g()
        for result in ((0, "1"), (1, "0"), (2, "0")):
            self.model.packet_reg, self.model.attached = 0, "0"
            self.model.attach_reply = result
            with self.subTest(result=result), cell.manual_request(2), \
                    patch.object(cell.time, "monotonic", side_effect=[0, 0, 15]), \
                    patch.object(cell.time, "sleep"), self.assertRaisesRegex(cell.Unavailable, "timed out"):
                self.radio.connect(options)
        self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 3)
        self.assertNotIn("AT+CGATT=1", self.model.commands)
        self.assertIsNone(self.model.apn)
        self.assertFalse(self.radio.desynced)

    def test_attach_late_success_and_roaming(self):
        options = self.detached_3g()
        for reg in (3, 5):
            self.model.attach_reply = (reg, "1")
            with cell.manual_request(2), self.assertRaisesRegex(cell.Unavailable, "registration denied"):
                self.radio.connect(options)
            self.assertIsNone(self.model.apn)
            options = self.detached_3g()
        self.model.attach_reply = (2, "0")

        def registered(_):
            self.model.packet_reg, self.model.attached = 1, "1"

        with patch.object(cell.time, "sleep", side_effect=registered), cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
        self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)

    def test_attach_numeric_error_restores_mode_without_retry(self):
        options = self.detached_3g()
        original = self.model.command

        def reject(cmd, prefix, timeout):
            if cmd == "AT+EDALLOW=1":
                self.assertEqual((self.model.cmee, timeout), ("1", 4))
                self.model.commands.append(cmd)
                raise cell.ATError("модем отклонил AT+EDALLOW", 107, "CME")
            return original(cmd, prefix, timeout)

        for mode in ("0", "1", "2"):
            self.model.cmee = mode
            self.model.commands.clear()
            with self.subTest(mode=mode), patch.object(self.model, "command", side_effect=reject), \
                    cell.manual_request(2), self.assertRaises(cell.ATError) as error:
                self.radio.connect(options)
            exc = error.exception
            self.assertEqual((exc.command, exc.family, exc.code), ("AT+EDALLOW", "CME", 107))
            self.assertEqual(self.model.cmee, mode)
            commands = self.model.commands
            expected = ["AT+CMEE?", "AT+EDALLOW=1"]
            if mode != "1":
                expected[1:1] = ["AT+CMEE=1", "AT+CMEE?"]
                expected += ["AT+CMEE=" + mode, "AT+CMEE?"]
            self.assertEqual(commands[commands.index("AT+CMEE?"):], expected)
            self.assertIsNone(self.model.apn)

    def test_attach_needs_confirmed_cmee_restore(self):
        options = self.detached_3g()
        original = self.model.command

        def ignore_restore(cmd, prefix, timeout):
            if cmd == "AT+CMEE=0":
                return []
            return original(cmd, prefix, timeout)

        with patch.object(self.model, "command", side_effect=ignore_restore), \
                cell.manual_request(2), self.assertRaisesRegex(cell.Unavailable, "CMEE restore"):
            self.radio.connect(options)
        self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)
        self.assertFalse(self.model.active)
        self.assertIsNone(self.model.apn)

    def test_attach_rejected_or_no_reply(self):
        options = self.detached_3g()
        original = self.model.command
        for message, desynced in (("модем отклонил AT+EDALLOW", False), ("тайм-аут ответа AT+EDALLOW", True)):
            def reject(cmd, prefix, timeout):
                if cmd == "AT+EDALLOW=1":
                    self.assertEqual(timeout, 4)
                    raise cell.ATError(message)
                return original(cmd, prefix, timeout)

            with patch.object(self.model, "command", side_effect=reject), cell.manual_request(2), \
                    self.assertRaises(cell.ATError):
                self.radio.connect(options)
            self.assertEqual(self.radio.desynced, desynced)
            self.assertEqual(self.model.cmee, "1" if desynced else "0")
            self.assertIsNone(self.model.apn)
            self.assertFalse(self.model.active)

    def test_sim2_delayed_apn_publication_never_rewrites(self):
        options = self.detached_3g()
        original = self.model.command
        delayed = [[], ['0,"IP",""']]

        def readback(cmd, *args, **kwargs):
            if cmd == "AT+CGDCONT?" and self.model.apn is not None and delayed:
                return delayed.pop(0)
            return original(cmd, *args, **kwargs)

        with patch.object(self.model, "command", side_effect=readback), \
                patch.object(cell.time, "sleep") as wait, cell.manual_request(2):
            self.assertTrue(self.radio.connect(options).ip)
        self.assertEqual(wait.call_count, 2)
        self.assertEqual(self.model.commands.count('AT+CGDCONT=0,"IP","internet"'), 1)
        self.assertEqual(self.model.permission_log, [(2, 1)])

    def test_new_apn_must_appear_without_overwriting_foreign_data(self):
        for rows, waits in (([], 8), (['0,"IP","ims"'], 0)):
            options = self.detached_3g()
            original = self.model.command

            def readback(cmd, *args, **kwargs):
                if cmd == "AT+CGDCONT?" and self.model.apn is not None:
                    return rows
                return original(cmd, *args, **kwargs)

            with self.subTest(rows=rows), patch.object(self.model, "command", side_effect=readback), \
                    patch.object(cell.time, "sleep") as wait, cell.manual_request(2), \
                    self.assertRaisesRegex(cell.Unavailable, "APN mismatch"):
                self.radio.connect(options)
            self.assertEqual(wait.call_count, waits)
            self.assertEqual(self.model.commands.count('AT+CGDCONT=0,"IP","internet"'), 1)
            self.assertFalse(self.model.active)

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
        self.model.if_id = 9
        self.enterContext(patch.object(cell.Path, "is_dir", return_value=True))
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
        self.assertEqual((state.cid, state.interface), (0, "ccmni9"))
        self.assertEqual(self.radio.connect(PROFILE), state)
        self.assertEqual(self.model.commands.count("AT+EDALLOW=1"), 1)
        self.assertEqual(self.radio.disconnect().number, 8)
        self.assertFalse(self.model.active)

    def test_adopt_existing_context(self):
        self.model.active = True
        state = self.radio.adopt()
        self.assertEqual(state.interface, "ccmni9")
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
                            if not bridge.pending:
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
                        self.assertEqual(props["Interface"], "ccmni9")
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
