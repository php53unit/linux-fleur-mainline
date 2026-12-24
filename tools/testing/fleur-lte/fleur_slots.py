#!/usr/bin/env python3
"""Выбор SIM для данных и режим ожидания двух SIM на MD1 Fleur."""
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
import time

from fleur_cellular import ATError, Radio, State, Unavailable, require


def links_down():
    devices = list(Path("/sys/class/net").glob("ccmni[0-9]*"))
    return bool(devices) and all(not (int((p / "flags").read_text(), 16) & 1) for p in devices)


class SlotRadio(Radio):
    # ESUO выбирает получателя AT-команд. Только EFUN меняет маску радио.
    def __init__(self, modem, idle=links_down, wait=time.sleep, initial_slot=1):
        super().__init__(modem)
        self.idle, self.wait = idle, wait
        require(initial_slot in (1, 2), "invalid initial slot")
        self.slot = initial_slot
        mask = self.power_mask()
        if mask:
            # После перезапуска адаптера маска 3 не определяет SIM для данных.
            self.slot = self.current_channel() if mask == 3 else mask
            self.verify(self.slot)

    def power_mask(self):
        mask = self.mask()
        fun = self.send("AT+CFUN?")
        if fun == [["0"]]:
            # После CFUN=0 на второй SIM остаются EFUN=1 и ESUO=5.
            # Маска другой SIM не должна менять выбор или включать радио.
            require(not self.owns_context, "radio off with owned context")
            if mask:
                require(mask == 3 - self.slot, "unexpected low power mask")
                self.verify_channel(self.slot)
                self.require_inactive()
            return 0
        require(mask and fun == [["1"]], "active channel mismatch")
        return mask

    def enable(self, on):
        if not on or self.power_mask() != 0:
            return super().enable(on)
        target = self.slot
        require(self.send("AT+CFUN?") == [["0"]], "unknown low power mode")
        self.send("AT+CFUN=1", 20)
        actual = self.mask()
        require(actual in (1, 2, 3), "radio enable not confirmed")
        if actual == 3:
            actual = target
        self.channel(actual)
        self.slot = actual
        self.verify(actual)
        if actual != target:
            return self.select(target)
        return self.snapshot()

    def mask(self):
        rows = self.send("AT+EFUN?")
        require(rows in ([["0"]], [["1"]], [["2"]], [["3"]]), "unknown radio mask")
        return int(rows[0][0])

    def verify(self, slot):
        mask = self.mask()
        if mask == 3:
            self.verify_channel(slot)
        require(mask in (slot, 3) and self.send("AT+CFUN?") == [["1"]],
                "active channel mismatch")

    def channel(self, slot):
        self.send(f"AT+ESUO={3 + slot}", 8)
        self.wait(0.45)

    def check_idle(self):
        require(self.idle() and not self.owns_context, "disconnect mobile data first")
        self.require_inactive()

    def current_channel(self, *, fresh=False):
        rows = self.send("AT+ESUO?", fresh=fresh)
        require(len(rows) == 1 and len(rows[0]) == 2 and rows[0][0] in ("4", "5")
                and rows[0][1] in ("4", "5"), "AT channel mismatch")
        return int(rows[0][0]) - 3

    def verify_channel(self, slot):
        require(self.current_channel() == slot, "AT channel mismatch")

    @contextmanager
    def peer_channel(self):
        # Это адресация команд, без смены SIM для данных или отключения радио.
        selected = self.slot
        peer = 3 - selected
        self.verify_channel(selected)
        self.verify(selected)
        mask = self.mask()
        require(mask in (selected, 3), "radio mask changed")
        try:
            self.channel(peer)
            self.verify_channel(peer)
            require(self.mask() == mask and self.send("AT+CFUN?") == [["1" if mask == 3 else "4"]],
                    "unexpected peer radio state")
            yield peer
        finally:
            if not self.desynced:
                try:
                    self.channel(selected)
                    self.verify_channel(selected)
                    self.verify(selected)
                    require(self.mask() == mask, "radio mask changed")
                except Exception as exc:
                    self.desynced = True
                    raise Unavailable("AT channel restore unconfirmed") from exc

    def dual_standby(self):
        self.verify(self.slot)
        if self.mask() == 3:
            return
        self.check_idle()
        with self.peer_channel():
            self.check_idle()
        self.check_idle()
        try:
            self.send("AT+EFUN=3", 30)
            self.wait(3)
            require(self.mask() == 3, "dual standby not confirmed")
            self.verify(self.slot)
            with self.peer_channel():
                self.check_idle()
        except Exception:
            if not self.desynced and self.mask() != self.slot:
                self.verify_channel(self.slot)
                self.check_idle()
                self.send(f"AT+EFUN={self.slot}", 30)
                self.wait(3)
                require(self.mask() == self.slot, "dual standby rollback failed")
                self.verify(self.slot)
            raise

    def clear_peer_permission(self):
        self.check_idle()
        with self.peer_channel():
            self.check_idle()
            self.send("AT+EDALLOW=0", 8)

    def allow_data(self, *, before_attach=False):
        if before_attach:
            require(self.idle() and not self.owns_context, "disconnect mobile data first")
        try:
            return super().allow_data(before_attach=before_attach)
        except ATError as exc:
            if (self.desynced or exc.command != "AT+EDALLOW"
                    or exc.family != "CME" or exc.code != 4117):
                raise
        # Как в handleMultiAllowError Xiaomi, повтор разрешён только один раз.
        print("CCCI: EDALLOW 4117, checking idle peer", flush=True)
        self.clear_peer_permission()
        self.check_idle()
        if not before_attach:
            require(self.snapshot().home_data, "home network changed")
            self.check_apn()
        print("CCCI: original AT channel verified, retrying EDALLOW once", flush=True)
        super().allow_data(before_attach=before_attach)

    def disconnect_confirmed(self):
        require(self.current_channel(fresh=True) == self.slot, "AT channel mismatch")
        return super().disconnect_confirmed()

    def disconnect(self):
        if self.owns_context:
            self.verify(self.slot)
        return super().disconnect()

    def snapshot(self):
        mask = self.power_mask()
        if not mask:
            return State(slot=self.slot)
        if mask == 3:
            self.verify_channel(self.slot)
        require(mask in (self.slot, 3), "active channel mismatch")
        return replace(super().snapshot(), slot=self.slot)

    def select(self, target):
        require(target in (1, 2), "invalid slot")
        before = self.slot
        self.verify(before)
        if target == before:
            return self.snapshot()
        self.check_idle()
        if self.mask() == 3:
            try:
                self.channel(target)
                self.verify(target)
                self.check_idle()
                self.slot = target
                return self.snapshot()
            except Exception:
                self.slot = before
                if not self.desynced:
                    try:
                        self.channel(before)
                        self.verify(before)
                    except Exception as exc:
                        self.desynced = True
                        raise Unavailable("slot rollback unconfirmed") from exc
                raise
        changed = False
        try:
            # Проверяем и второй канал, не активируя контекст и не читая идентификаторы.
            self.channel(target)
            require(self.send("AT+CFUN?") == [["4"]], "target not in standby")
            self.check_idle()
            self.channel(before)
            self.verify(before)
            self.check_idle()
            changed = True
            self.send(f"AT+EFUN={target}", 30)
            self.wait(3)
            require(self.mask() == target and self.send("AT+CFUN?") == [["4"]],
                    "old channel not in standby")
            self.channel(target)
            self.verify(target)
            self.check_idle()
            self.slot = target
            return self.snapshot()
        except Exception:
            # После тайм-аута нельзя связывать запоздалый OK с откатом.
            if not self.desynced:
                try:
                    self.channel(before)
                    if changed and self.mask() != before:
                        self.send(f"AT+EFUN={before}", 30)
                        self.wait(3)
                    self.verify(before)
                    self.slot = before
                except Exception as exc:
                    self.desynced = True
                    raise Unavailable("slot rollback unconfirmed") from exc
            raise
