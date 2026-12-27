#!/usr/bin/python3
"""Состояние Cellular без идентификаторов SIM и сетевых секретов."""
from dataclasses import asdict, dataclass, replace
import json
import os
import re
from pathlib import Path
import stat
import subprocess
import tempfile

from fleur_cellular import APNS, DATA_PORTS, PORT, Unavailable, manual_request, require

STATE_PATH = Path("/var/lib/fleur-cellular/state.json")


@dataclass(frozen=True)
class Preference:
    radio: bool
    slot: int
    data: bool

    def checked(self):
        require(type(self.radio) is bool and type(self.data) is bool
                and type(self.slot) is int and self.slot in (1, 2)
                and (not self.data or self.radio),
                "invalid cellular preference")
        return self


class Store:
    def __init__(self, path=STATE_PATH):
        self.path = Path(path)

    def directory(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = self.path.parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "unsafe state directory")

    def load(self):
        try:
            info = self.path.parent.lstat()
        except FileNotFoundError:
            return None
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and not info.st_mode & 0o077, "unsafe state directory")
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "r", encoding="utf-8") as f:
            info = os.fstat(f.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                    and not info.st_mode & 0o077 and info.st_size <= 256, "unsafe state file")
            value = json.load(f)
        require(type(value) is dict and set(value) == {"radio", "slot", "data"}, "invalid state file")
        return Preference(**value).checked()

    def save(self, value):
        value.checked()
        self.directory()
        fd, name = tempfile.mkstemp(prefix=".state-", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(asdict(value), f, sort_keys=True)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(name):
                os.unlink(name)


def updated(previous, state, action):
    # Отключение радио или смена SIM отменяет передачу данных.
    old = previous or Preference(state.power, state.slot, False)
    if action == "radio":
        return replace(old, radio=state.power, slot=state.slot, data=old.data and state.power
                       and state.slot == old.slot).checked()
    if action == "slot":
        return replace(old, radio=state.power, slot=state.slot, data=False).checked()
    if action == "connect":
        return Preference(state.power, state.slot, bool(state.ip)).checked()
    if action == "disconnect":
        return replace(old, data=False).checked()
    raise ValueError(action)


def restore_radio(radio, pref):
    pref.checked()
    state = radio.snapshot()
    if not state.power:
        # Пока радио выключено, запоминаем выбор для следующего включения.
        radio.slot = pref.slot
        state = radio.enable(True) if pref.radio else radio.snapshot()
    else:
        if state.slot != pref.slot:
            state = radio.select(pref.slot)
        if not pref.radio:
            state = radio.enable(False)
    require(state.power == pref.radio and state.slot == pref.slot, "radio restore not confirmed")
    return state


def nm(*args):
    result = subprocess.run(["nmcli", "--wait", "45", *args], capture_output=True,
                            text=True, timeout=50, env={**os.environ, "LC_ALL": "C"})
    if result.returncode == 3:
        raise TimeoutError("NetworkManager timeout")
    if result.returncode:
        raise Unavailable("NetworkManager command failed")
    return result.stdout.strip()


def sync_wwan(pref):
    current = nm("-t", "radio", "wwan")
    require(current in ("enabled", "disabled"), "unknown WWAN state")
    if (current == "enabled") != pref.radio:
        nm("radio", "wwan", "on" if pref.radio else "off")
    require(nm("-t", "radio", "wwan") == ("enabled" if pref.radio else "disabled"),
            "WWAN restore not confirmed")


# Раздельные UUID исключают запуск чужого APN после переключения SIM.
PROFILE_IDS = {1: "f20ee8bb-e9c3-4dcc-9c17-1b8df5f630c1",
               2: "15bb52b7-e2d7-4c1a-9a9e-85e6329eea08"}


def profile_active(slot):
    active = nm("-t", "-f", "UUID,DEVICE", "connection", "show", "--active")
    ours = False
    for line in active.splitlines():
        uuid, _, device = line.partition(":")
        if device == PORT or device in DATA_PORTS:
            require(uuid == PROFILE_IDS[slot], "another connection owns the modem")
            ours = True
    return ours


def cancel_preparing(slot, can_cancel):
    # nmcli завершает ожидание, но запрос в NetworkManager может остаться.
    # Отменяем только подготовку своего профиля по пути конкретной активации.
    active = nm("-t", "-f", "UUID,DEVICE,STATE,ACTIVE-PATH", "connection", "show", "--active")
    for row in active.splitlines():
        parts = row.split(":")
        if len(parts) != 4 or parts[:3] != [PROFILE_IDS[slot], PORT, "activating"]:
            continue
        if not re.fullmatch(r"/org/freedesktop/NetworkManager/ActiveConnection/[0-9]+", parts[3]):
            continue
        if can_cancel() and nm("-g", "GENERAL.STATE", "device", "show", PORT).split(" ", 1)[0] == "40":
            nm("connection", "down", "apath", parts[3])
        return


def activate_data(slot, still_wanted, *, can_cancel=None, gate=None):
    uuid = PROFILE_IDS[slot]
    apn = APNS[slot]
    require(not profile_active(slot) and still_wanted(), "connection state changed")
    profiles = nm("-t", "-f", "UUID", "connection", "show").splitlines()
    if uuid not in profiles:
        nm("connection", "add", "save", "no", "type", "gsm", "ifname", PORT,
           "con-name", f"Fleur LTE SIM {slot}", "connection.uuid", uuid,
           "gsm.apn", apn, "gsm.home-only", "yes", "gsm.auto-config", "no",
           "connection.autoconnect", "no", "ipv4.method", "auto",
           "ipv4.route-metric", "4400", "ipv4.dns-priority", "650", "ipv6.method", "disabled")
    fields = nm("-g", "connection.type,connection.interface-name,gsm.apn,gsm.home-only,"
                "connection.autoconnect,ipv4.method,ipv6.method,gsm.auto-config",
                "connection", "show", "uuid", uuid).splitlines()
    require(fields == ["gsm", PORT, apn, "yes", "no", "auto", "disabled", "no"],
            "unexpected connection profile")
    require(not profile_active(slot) and still_wanted(), "connection state changed")
    try:
        with (manual_request if gate is None else gate)(slot):
            nm("connection", "up", "uuid", uuid, "ifname", PORT)
    except (TimeoutError, subprocess.TimeoutExpired) as exc:
        if can_cancel is not None:
            cancel_preparing(slot, can_cancel)
        raise Unavailable("mobile activation timed out") from exc


def deactivate_data(slot, still_wanted):
    require(profile_active(slot) and still_wanted(), "connection state changed")
    nm("connection", "down", "uuid", PROFILE_IDS[slot])


def stopping():
    try:
        result = subprocess.run(["systemctl", "is-system-running"], capture_output=True,
                                text=True, timeout=3)
        return result.stdout.strip() in ("stopping", "offline")
    except (OSError, subprocess.TimeoutExpired):
        return True
