#!/usr/bin/python3
"""Проверки сохранения Cellular без телефона и системной шины."""
from pathlib import Path
import os
import tempfile
import fleur_cellular as cell
import unittest
from unittest.mock import patch

from fleur_cellular import State, Unavailable
from fleur_slots import SlotRadio
import fleur_state as s


class PowerModel:
    def __init__(self, mask):
        self.mask = mask
        self.channel = mask or 1
        self.commands = []

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        if command == "AT+EFUN?":
            return [str(self.mask)]
        if command.startswith("AT+ESUO="):
            self.channel = int(command[-1]) - 3
            return []
        if command.startswith("AT+EFUN="):
            self.mask = int(command[-1])
            return []
        if command == "AT+CFUN=0":
            self.mask = 0
            return []
        if command == "AT+CFUN=1":
            self.mask = self.channel = 1
            return []
        if command == "AT+CFUN?":
            return [str(0 if not self.mask else 1 if self.mask == self.channel else 4)]
        return {"AT+CPIN?": ["READY"], "AT+CEREG?": ["0,1"], "AT+CGATT?": ["1"],
                "AT+COPS?": ['0,0,"Test",7'], "AT+CSQ": ["13,99"],
                "AT+CGACT?": ["0,0"]}[command]


class ResidualMask(PowerModel):
    # На SIM 2 после CFUN=0 остались ESUO=5,4 и EFUN=1.
    def __init__(self, slot=2):
        super().__init__(3)
        self.channel = slot
        self.off = False
        self.active = False

    def command(self, command, prefix, timeout=10):
        self.commands.append(command)
        if command == "AT+ESUO?":
            return [f"{self.channel + 3},4"]
        if command == "AT+CFUN=0":
            self.off = True
            self.mask = 3 - self.channel
            return []
        if command == "AT+CFUN=1":
            self.off = False
            self.mask = 3
            return []
        if command == "AT+CFUN?":
            return ["0" if self.off else "1" if self.mask & self.channel else "4"]
        if command == "AT+CGACT?":
            return ["0,0", f"1,{int(self.active)}"]
        self.commands.pop()
        return super().command(command, prefix, timeout)


class StateTests(unittest.TestCase):
    def test_residual_mask_off_poll_restart_and_on(self):
        for slot in (1, 2):
            with self.subTest(slot=slot):
                modem = ResidualMask(slot)
                radio = SlotRadio(modem, lambda: True, lambda _: None, initial_slot=slot)
                off = radio.enable(False)
                self.assertEqual((off.number, off.slot, modem.mask), (3, slot, 3 - slot))
                self.assertEqual(s.updated(s.Preference(True, slot, True), off, "radio"),
                                 s.Preference(False, slot, False))
                for _ in range(4):
                    self.assertEqual(radio.snapshot(), off)
                self.assertEqual(radio.disconnect(), off)
                self.assertEqual(radio.enable(False), off)
                self.assertEqual(modem.commands.count("AT+CFUN=0"), 1)
                radio = SlotRadio(modem, lambda: True, lambda _: None, initial_slot=slot)
                self.assertEqual(radio.snapshot(), off)
                state = s.restore_radio(radio, s.Preference(True, slot, True))
                self.assertEqual((state.power, state.slot, modem.channel), (True, slot, slot))
                self.assertEqual(modem.commands.count("AT+CFUN=1"), 1)
                self.assertFalse(any(c.startswith(("AT+EAPNACT", "AT+EDALLOW", "AT+EFUN=",
                                                   "AT+CGDCONT=")) for c in modem.commands))

    def test_residual_mask_blocks_wrong_channel_or_active_context(self):
        for fault in ("channel", "active", "standby", "mask"):
            with self.subTest(fault=fault):
                modem = ResidualMask()
                modem.off = fault != "standby"
                modem.mask = 3 if fault == "mask" else 1
                modem.active = fault == "active"
                if fault == "channel":
                    modem.channel = 1
                with self.assertRaises(Unavailable):
                    SlotRadio(modem, lambda: True, lambda _: None, initial_slot=2)
                self.assertFalse(any("=" in cmd for cmd in modem.commands))

    def test_store_and_permissions(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "private" / "state.json"
            store = s.Store(path)
            self.assertIsNone(store.load())
            value = s.Preference(True, 1, True)
            store.save(value)
            self.assertEqual(store.load(), value)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
            store.save(s.Preference(False, 2, False))
            self.assertEqual(store.load(), s.Preference(False, 2, False))
            path.chmod(0o644)
            with self.assertRaises(Unavailable):
                store.load()
            path.unlink()
            path.symlink_to("/dev/null")
            with self.assertRaises(OSError):
                store.load()

    def test_invalid_preferences(self):
        for value in (s.Preference(False, 1, True), s.Preference(False, 2, True),
                      s.Preference(True, 3, False), s.Preference(1, 1, False),
                      s.Preference(True, True, False)):
            with self.assertRaises(Unavailable):
                value.checked()

    def test_user_actions(self):
        connected = State(True, True, 1, True, lte=True, ip=("address", "gateway"), slot=1)
        pref = s.updated(None, connected, "connect")
        self.assertEqual(pref, s.Preference(True, 1, True))
        self.assertEqual(s.updated(pref, connected, "disconnect"), s.Preference(True, 1, False))
        self.assertEqual(s.updated(pref, State(slot=1), "radio"), s.Preference(False, 1, False))
        self.assertEqual(s.updated(pref, State(True, slot=2), "slot"), s.Preference(True, 2, False))

    def test_radio_and_slot_restoration(self):
        for initial in (0, 1, 2):
            for power, slot in ((False, 1), (False, 2), (True, 1), (True, 2)):
                with self.subTest(initial=initial, power=power, slot=slot):
                    modem = PowerModel(initial)
                    radio = SlotRadio(modem, lambda: True, lambda _: None)
                    state = s.restore_radio(radio, s.Preference(power, slot, False))
                    self.assertEqual((state.power, state.slot), (power, slot))
                    self.assertFalse(any("EAPNACT" in cmd for cmd in modem.commands))
                    if power:
                        self.assertEqual(modem.mask, slot)
                    else:
                        self.assertEqual(modem.mask, 0)

    def test_wwan_sync(self):
        with patch.object(s, "nm", side_effect=["disabled", "", "enabled"]) as nm:
            s.sync_wwan(s.Preference(True, 1, False))
            self.assertIn(("radio", "wwan", "on"), [c.args for c in nm.call_args_list])
        with patch.object(s, "nm", return_value="unknown"):
            with self.assertRaises(Unavailable):
                s.sync_wwan(s.Preference(True, 1, False))

    def test_gate_only_around_up(self):
        calls = []
        def nm(*args):
            calls.append((args[:2], cell.consume_request(slot)))
            if args[0] == "-g":
                return "\n".join(("gsm", s.PORT, s.APNS[slot], "yes", "no", "auto", "disabled", "no"))
            return ""
        with patch.object(cell, "_MANUAL", b"\0fleur-ccci-test-%d" % os.getpid()), \
                patch.object(cell.pwd, "getpwnam") as user, patch.object(s, "nm", side_effect=nm):
            user.return_value.pw_uid = os.getuid()
            for slot in (1, 2):
                calls.clear()
                s.activate_data(slot, lambda: True)
                self.assertFalse(cell.consume_request(slot))
                self.assertEqual([args for args, allowed in calls if allowed], [("connection", "up")])

    def test_timeout_cancels_only_pending_activation(self):
        path = "/org/freedesktop/NetworkManager/ActiveConnection/12"
        for slot in (1, 2):
            uuid = s.PROFILE_IDS[slot]
            fields = "\n".join(("gsm", s.PORT, s.APNS[slot], "yes", "no", "auto", "disabled", "no"))
            record = f"{uuid}:{s.PORT}:activating:{path}"
            for failure in (TimeoutError(), s.subprocess.TimeoutExpired("nmcli", 50)):
                with patch.object(s, "manual_request"), patch.object(s, "nm",
                        side_effect=["", uuid, fields, "", failure, record, "40 (connecting (prepare))", ""]) as nm:
                    with self.assertRaisesRegex(Unavailable, "timed out"):
                        s.activate_data(slot, iter([True, True]).__next__, can_cancel=lambda: True)
                    self.assertEqual(nm.call_args.args, ("connection", "down", "apath", path))

            for row, status, wanted in (
                (record.replace(uuid, s.PROFILE_IDS[3 - slot]), "40", True),
                (record.replace(s.PORT, "wlan0"), "40", True),
                (record.replace("activating", "activated"), "40", True),
                (record.replace(path, "/invalid"), "40", True),
                (record, "100 (connected)", True),
                (record, "40", False),
                ("", "40", True),
            ):
                with self.subTest(slot=slot, row=row), patch.object(s, "nm", side_effect=[row, status]) as nm:
                    s.cancel_preparing(slot, lambda: wanted)
                    self.assertFalse(any(c.args[:2] == ("connection", "down") for c in nm.call_args_list))

    def test_nmcli_timeout_exit_status(self):
        with patch.object(s.subprocess, "run", return_value=s.subprocess.CompletedProcess([], 3)):
            with self.assertRaises(TimeoutError):
                s.nm("connection", "show")

    def test_second_link_also_checks_profile_owner(self):
        for slot, dev in ((1, "ccmni9"), (2, "ccmni2"), (2, "ccmni5")):
            with patch.object(s, "nm", return_value=s.PROFILE_IDS[slot] + ":" + dev):
                self.assertTrue(s.profile_active(slot))
                with self.assertRaises(Unavailable):
                    s.profile_active(3 - slot)

    def test_activate_only_validated_profile(self):
        self.enterContext(patch.object(cell, "_MANUAL", b"\0fleur-ccci-test-%d" % os.getpid()))
        for slot, apn in ((1, "internet.mts.ru"), (2, "internet")):
            uuid = s.PROFILE_IDS[slot]
            fields = "\n".join(("gsm", s.PORT, apn, "yes", "no", "auto", "disabled", "no"))
            with patch.object(s, "nm", side_effect=["", "", "", fields, "", ""]) as nm:
                s.activate_data(slot, lambda: True)
                add = nm.call_args_list[2].args
                self.assertEqual(add[:4], ("connection", "add", "save", "no"))
                for name, value in (("connection.autoconnect", "no"), ("gsm.home-only", "yes"),
                                    ("gsm.apn", apn), ("connection.uuid", uuid)):
                    self.assertEqual(add[add.index(name) + 1], value)
                self.assertEqual(nm.call_args_list[-1].args,
                                 ("connection", "up", "uuid", uuid, "ifname", s.PORT))
            with patch.object(s, "nm", side_effect=["", uuid, "unexpected"]) as nm:
                with self.assertRaises(Unavailable):
                    s.activate_data(slot, lambda: True)
                self.assertEqual(nm.call_count, 3)
            with patch.object(s, "nm", side_effect=["", uuid, fields, ""]) as nm:
                with self.assertRaises(Unavailable):
                    s.activate_data(slot, iter([True, False]).__next__)
                self.assertEqual(nm.call_count, 4)
            with patch.object(s, "nm", return_value="other:" + s.PORT) as nm:
                for op in (s.activate_data, s.deactivate_data):
                    with self.assertRaises(Unavailable):
                        op(slot, lambda: True)
                self.assertEqual(nm.call_count, 2)
            with patch.object(s, "nm", side_effect=[uuid + ":ccmni0", ""]) as nm:
                s.deactivate_data(slot, lambda: True)
                self.assertEqual(nm.call_args_list[-1].args, ("connection", "down", "uuid", uuid))


if __name__ == "__main__":
    unittest.main()
