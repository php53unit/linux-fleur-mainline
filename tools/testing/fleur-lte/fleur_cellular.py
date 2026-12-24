#!/usr/bin/env python3
"""Модем Fleur в уже работающем сеансе MD1. Только домашний IPv4 CID 0."""
from contextlib import contextmanager
from dataclasses import dataclass
import fcntl
import os
from pathlib import Path
import pwd
import socket
import struct
import time

from ccmni_probe import at, context, DEV

ATError = at["ModemError"]
APN = "internet.mts.ru"
# Профили привязаны к проверенным слотам. Чужой APN не отправляем в модем.
APNS = {1: APN, 2: "internet"}
PORT = "ttyC0"

# Значения AcT из +COPS и соответствующие флаги MMModemAccessTechnology.
LTE = 1 << 14
UTRAN = {"2": 1 << 5, "4": 1 << 6, "5": 1 << 7, "6": 1 << 8}
MEGAFON = {"25002", "мегафон", "megafon"}
_MANUAL = b"\0fleur-phosh-data-sim"


def supports_data(slot, technology, operator):
    if slot == 1:
        return technology == LTE
    return (slot == 2 and operator.strip().casefold() in MEGAFON
            and (technology == LTE or technology in UTRAN.values()))


@contextmanager
def manual_request(slot):
    # Короткоживущая отметка только на время ручного nmcli up. Исчезает при выходе.
    require(slot in APNS, "unknown manual request slot")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as marker:
        marker.bind(_MANUAL + str(slot).encode("ascii"))
        marker.listen(0)
        yield


def consume_request(slot):
    # На системной шине Connect приходит от NetworkManager даже при автозапуске.
    # Проверяем владельца отметки. Второй запрос без нового нажатия не проходит.
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.setblocking(False)
        try:
            client.connect(_MANUAL + str(slot).encode("ascii"))
            _, uid, _ = struct.unpack("iII", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            return uid == pwd.getpwnam("phosh").pw_uid
        except (OSError, KeyError):
            return False


class Unavailable(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Unavailable(reason)


def running():
    return (Path("/sys/kernel/ccci/boot").read_text().startswith("md1:4 ") and
            Path("/sys/class/net", DEV).is_dir())


@dataclass(frozen=True)
class State:
    power: bool = False
    sim: bool = False
    reg: int = 4
    attached: bool = False
    operator: str = ""
    lte: bool = False
    quality: tuple = (0, False)
    ip: tuple = ()
    slot: int = 1
    utran: int = 0

    @property
    def technology(self):
        return LTE if self.lte else self.utran

    @property
    def home_data(self):
        return (self.power and self.sim and self.reg == 1 and self.attached
                and supports_data(self.slot, self.technology, self.operator))

    @property
    def number(self):
        if not self.power:
            return 3
        if self.ip:
            return 11
        if self.sim and self.reg in (1, 5):
            return 8
        return 7 if self.reg == 2 else 6


def validate_options(options, apn=APN):
    # Разрешён только фиксированный профиль выбранной карты без учётных данных.
    require(set(options) <= {"apn", "allow-roaming", "ip-type", "allowed-auth", "profile-id"},
            "unsupported profile")
    # libmm-glib 1.24 передаёт -1, если профиль не задан явно.
    require(options.get("profile-id", -1) in (-1, 0), "unknown CID")
    require(options.get("apn") == apn and options.get("ip-type") == 1 and
            options.get("allow-roaming") is False, "home IPv4 profile required")


def open_port():
    require(running(), "MD1 not ready")
    fd = os.open("/dev/" + PORT, os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY | os.O_CLOEXEC)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return fd
    except BaseException:
        os.close(fd)
        raise


class Radio:
    def __init__(self, modem):
        self.modem = modem
        self.slot = 1
        self.owns_context = False
        self.desynced = False

    def send(self, command, timeout=4):
        require(not self.desynced, "AT desynchronized")
        prefix = command.split("=")[0].rstrip("?")[2:] + ":"
        try:
            return [at["fields"](line) for line in
                    self.modem.command(command, prefix, timeout=timeout)]
        except ATError as exc:
            # Для восстановления важна команда, вернувшая ошибку. Аргументы не сохраняем.
            exc.command = command.partition("=")[0]
            # После тайм-аута запоздалый OK нельзя относить к следующей команде.
            if not str(exc).startswith("модем отклонил "):
                self.desynced = True
            raise

    def read(self, command):
        try:
            rows = self.send(command)
        except ATError:
            if self.desynced:
                raise
            return []
        return rows[0] if len(rows) == 1 else []

    def active(self):
        rows = self.send("AT+CGACT?")
        states = [r[1] for r in rows if len(r) == 2 and r[0] == "0"]
        require(states in (["0"], ["1"]), "ambiguous CID 0")
        return states == ["1"]

    def snapshot(self):
        fun = self.read("AT+CFUN?")
        require(fun in (["0"], ["1"]), "unknown radio state")
        if fun == ["0"]:
            return State()
        sim = self.read("AT+CPIN?") == ["READY"]
        registration = self.read("AT+CEREG?")
        attached = self.read("AT+CGATT?") == ["1"]
        cops = self.read("AT+COPS?")
        operator = cops[2] if len(cops) > 2 and cops[1] in ("0", "1", "2") else ""
        if len(operator) > 64 or not operator.isprintable():
            operator = ""
        # При отсутствии AcT в COPS используем явный AcT из расширенного CEREG.
        act = cops[3] if len(cops) >= 4 else ""
        if not act and len(registration) >= 5:
            act = registration[4]
        utran = UTRAN.get(act, 0)
        if utran:
            # В 3G статус EPS может оставаться от предыдущего подключения LTE.
            registration = self.read("AT+CGREG?")
        reg = int(registration[1]) if len(registration) > 1 and registration[1] in tuple("012345") else 4
        lte = act == "7"
        csq = self.read("AT+CSQ")
        rssi = int(csq[0]) if csq and csq[0].isdigit() else 99
        quality = (round(rssi * 100 / 31), True) if 0 <= rssi <= 31 else (0, False)
        ip = ()
        if self.owns_context:
            if not self.active():
                self.owns_context = False
            else:
                ip = self.address()
        return State(True, sim, reg, attached, operator, lte, quality, ip, self.slot, utran)

    def address(self):
        try:
            return context(self.modem)
        except ATError as exc:
            if not str(exc).startswith("модем отклонил "):
                self.desynced = True
            raise

    def cid_zero(self):
        rows = self.send("AT+CGDCONT?")
        require(all(len(r) >= 3 and r[0].isascii() and r[0].isdecimal()
                    and r[0] == str(int(r[0])) for r in rows), "invalid PDP definition")
        selected = [r for r in rows if r[0] == "0"]
        require(len(selected) <= 1, "duplicate CID 0")
        return selected[0] if selected else None

    def check_apn(self, *, prepare=False):
        row = self.cid_zero()
        if row is None and prepare and self.slot == 2:
            # Создаём только отсутствующий CID. Даже пустой чужой профиль сохраняем.
            self.require_inactive()
            require(self.snapshot().home_data, "home network changed")
            require(self.cid_zero() is None, "CID 0 changed")
            self.send(f'AT+CGDCONT=0,"IP","{APNS[2]}"')
            row = self.cid_zero()
            self.require_inactive()
            require(self.snapshot().home_data, "home network changed")
        require(row is not None and row[1] in ("IPV4V6", "IP")
                and row[2].lower() == APNS[self.slot], "APN mismatch")

    def adopt(self):
        # Вызывается только для подтверждённого временного профиля NetworkManager.
        now = self.snapshot()
        require(now.home_data and self.active(), "existing home context not confirmed")
        self.check_apn()
        self.address()
        self.owns_context = True
        return self.snapshot()

    def allow_data(self):
        # В режиме CMEE=0 даже отказ с кодом приходит как обычный ERROR.
        mode = self.send("AT+CMEE?")
        require(mode in ([["0"]], [["1"]], [["2"]]), "unknown CMEE mode")
        change = mode != [["1"]]
        if change:
            self.send("AT+CMEE=1")
        try:
            if change:
                require(self.send("AT+CMEE?") == [["1"]], "numeric CMEE not confirmed")
            self.send("AT+EDALLOW=1")
        finally:
            # После тайм-аута нельзя принять поздний ответ за подтверждение возврата.
            if change and not self.desynced:
                self.send("AT+CMEE=" + mode[0][0])
                require(self.send("AT+CMEE?") == mode, "CMEE restore not confirmed")

    def connect(self, options):
        validate_options(options, APNS[self.slot])
        now = self.snapshot()
        require(now.home_data, "home mobile network required")
        if now.ip:
            return now
        require(not self.active(), "CID already in use")
        require(consume_request(self.slot), "manual data request required")
        self.check_apn(prepare=True)
        self.allow_data()
        self.send(f'AT+EAPNACT=1,"{APNS[self.slot]}","default",0', 30)
        self.owns_context = True
        try:
            for _ in range(10):
                if self.active():
                    state = self.snapshot()
                    require(state.ip and state.home_data, "mobile context not confirmed")
                    return state
                time.sleep(0.3)
            raise Unavailable("CID 0 activation failed")
        except Exception:
            if not self.desynced:
                self.disconnect()
            raise

    def disconnect(self):
        if self.owns_context and self.active():
            # Обычное завершение default PDN по deactivateDataCall Xiaomi.
            self.send("AT+EAPNACT=0,0,1", 20)
            for _ in range(10):
                if not self.active():
                    break
                time.sleep(0.3)
            else:
                raise Unavailable("CID 0 still active")
        self.owns_context = False
        return self.snapshot()

    def require_inactive(self):
        # Пустой ответ на CGACT? не подтверждает отсутствие чужих соединений.
        rows = self.send("AT+CGACT?")
        require(rows.count(["0", "0"]) == 1 and
                all(len(r) == 2 and r[0].isdigit() and r[1] == "0" for r in rows) and
                len({int(r[0]) for r in rows}) == len(rows),
                "unknown or active PDN")

    def enable(self, on):
        state = self.snapshot()
        if state.power == on:
            return state
        if not on:
            self.disconnect()
            self.require_inactive()
        self.send("AT+CFUN=1" if on else "AT+CFUN=0", 20)
        state = self.snapshot()
        require(state.power == on, "radio change not confirmed")
        return state
