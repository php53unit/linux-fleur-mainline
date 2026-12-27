#!/usr/bin/env python3
"""Модем Fleur в уже работающем сеансе MD1. Домашний IPv4 на CID 0 или CID 1."""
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
# По port_cfg.c и ccci_get_ccmni_channel() номер 8 зарезервирован для LAN.
DATA_PORTS = tuple(f"ccmni{i}" for i in range(21) if i != 8)
# На МТС подтверждён только CID 0. Номер порта определяет EPDN для обеих SIM.
DATA_CONTEXTS = ((1, 0), (2, 0), (2, 1))

# Значения AcT из +COPS и соответствующие флаги MMModemAccessTechnology.
LTE = 1 << 14
UTRAN = {"2": 1 << 5, "4": 1 << 6, "5": 1 << 7, "6": 1 << 8}
MEGAFON = {"25002", "мегафон", "megafon"}
_MANUAL = b"\0fleur-phosh-data-sim"
_RESTORE = b"\0fleur-restore-data-sim"


def supports_data(slot, technology, operator):
    if slot == 1:
        return technology == LTE
    return (slot == 2 and operator.strip().casefold() in MEGAFON
            and (technology == LTE or technology in UTRAN.values()))


def supports_attach(slot, technology, operator):
    return slot == 2 and technology in UTRAN.values() and supports_data(slot, technology, operator)


@contextmanager
def manual_request(slot):
    # Короткоживущая отметка только на время ручного nmcli up. Исчезает при выходе.
    require(slot in APNS, "unknown manual request slot")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as marker:
        marker.bind(_MANUAL + str(slot).encode("ascii"))
        marker.listen(0)
        yield


@contextmanager
def restore_request(slot):
    # Восстановление разрешает только root после проверки сохранённого выбора.
    require(slot in APNS and os.geteuid() == 0, "invalid restore request")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as marker:
        marker.bind(_RESTORE + str(slot).encode("ascii"))
        marker.listen(0)
        yield


def consume_request(slot, *, manual_only=False):
    # NM всегда вызывает Connect сам. Разрешаем только живую отметку
    # нажатия Phosh либо однократного восстановления от root.
    for prefix, allowed in ((_MANUAL, "phosh"), (_RESTORE, "root")):
        if manual_only and prefix == _RESTORE:
            continue
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.setblocking(False)
            try:
                client.connect(prefix + str(slot).encode("ascii"))
                _, uid, _ = struct.unpack("iII", client.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                expected = 0 if allowed == "root" else pwd.getpwnam("phosh").pw_uid
                if uid == expected:
                    return True
            except (OSError, KeyError):
                pass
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
    attached: bool | None = False
    operator: str = ""
    lte: bool = False
    quality: tuple = (0, False)
    ip: tuple = ()
    slot: int = 1
    utran: int = 0
    attachable: bool = False
    cid: int | None = None
    data_port: str | None = None

    @property
    def interface(self):
        if not self.ip:
            return DEV
        require((self.slot, self.cid) in DATA_CONTEXTS
                and self.data_port in DATA_PORTS, "unverified data port")
        return self.data_port

    @property
    def registration(self):
        # Голосовая регистрация может быть домашней даже при отказе PS.
        # Явный отказ сохраняем для диагностики через Modem3gpp.
        return 1 if self.attachable and self.reg == 0 else self.reg

    @property
    def technology(self):
        return LTE if self.lte else self.utran

    @property
    def home_data(self):
        return (self.power and self.sim and self.reg == 1 and self.attached is True
                and supports_data(self.slot, self.technology, self.operator))

    @property
    def number(self):
        if not self.power:
            return 3
        if self.ip:
            return 11
        if self.sim and (self.attachable or self.reg in (1, 5)):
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
        self.owned_cid = None
        self.data_port = None
        self.resume = None
        self.desynced = False
        self._last_ps_check = None

    @property
    def owns_context(self):
        return self.owned_cid is not None

    def send(self, command, timeout=4, *, fresh=False):
        require(not self.desynced, "AT desynchronized")
        prefix = command.split("=")[0].rstrip("?")[2:] + ":"
        try:
            query = self.modem.confirmed_query if fresh else self.modem.command
            return [at["fields"](line) for line in query(command, prefix, timeout=timeout)]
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

    def voice_command(self, command):
        require(not self.desynced, "AT desynchronized")
        try:
            return self.modem.confirmed_voice_command(command)
        except ATError as exc:
            # После тайм-аута ответ вызова нельзя относить к следующей команде.
            if not str(exc).startswith("модем отклонил "):
                self.desynced = True
            raise

    def active_cids(self, *, fresh=False):
        rows = self.send("AT+CGACT?", fresh=fresh)
        active = self.parse_cids(rows)
        if self.owns_context:
            # Пропуск строки CID 1 в неполном ответе не подтверждает отключение.
            require(any(row[0] == str(self.owned_cid) for row in rows), "missing owned CID")
        return active

    @staticmethod
    def parse_cids(rows):
        require(all(len(r) == 2 and r[0].isascii() and r[0].isdecimal()
                    and r[0] == str(int(r[0])) and r[1] in ("0", "1") for r in rows),
                "invalid context state")
        states = {int(cid): status for cid, status in rows}
        require(0 in states and len(states) == len(rows), "ambiguous context state")
        return {cid for cid, status in states.items() if status == "1"}

    def active(self):
        return self.owned_cid in self.active_cids()

    def session_port(self, cid):
        require((self.slot, cid) in DATA_CONTEXTS, "unexpected context")
        # IF ID выдаётся при активации. CID может остаться прежним при
        # назначении другого порта. Фоновый опрос не повторяет запрос ifst.
        require(not self.desynced, "AT desynchronized")
        try:
            index, rows = self.modem.pdn_interface(cid)
        except ATError as exc:
            if not str(exc).startswith("модем отклонил "):
                self.desynced = True
            raise
        require(self.parse_cids(rows) == {cid}, "context changed during interface lookup")
        self.check_apn(cid=cid)
        name = f"ccmni{index}"
        require(name in DATA_PORTS, "unsupported data port")
        require(Path("/sys/class/net", name).is_dir(), "missing data port")
        return name

    def release_context(self):
        self.owned_cid = self.data_port = None

    def snapshot(self):
        fun = self.read("AT+CFUN?")
        require(fun in (["0"], ["1"]), "unknown radio state")
        if fun == ["0"]:
            return State()
        sim = self.read("AT+CPIN?") == ["READY"]
        registration = self.read("AT+CEREG?")
        packet = self.read("AT+CGATT?")
        attached = packet == ["1"] if packet in (["0"], ["1"]) else None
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
        attachable = False
        # Только явно полученный CGREG: <n>,4 допускает проверку домашней
        # голосовой сети. Пустой ответ и ERROR тоже дают reg=4 в ModemManager.
        diagnostic = None
        if (sim and not self.owns_context and attached is False
                and supports_attach(self.slot, utran, operator)):
            unknown = (reg == 4 and len(registration) >= 2
                       and registration[0] in ("0", "1", "2") and registration[1] == "4")
            if reg in (0, 1, 3) or unknown:
                voice = self.read("AT+CREG?")
                attachable = (len(voice) >= 2 and voice[0] in ("0", "1", "2")
                              and voice[1] == "1")
            if reg == 4:
                diagnostic = ("unreadable" if not unknown else
                              "unknown-home" if attachable else "unknown-no-home")
        if diagnostic and diagnostic != self._last_ps_check:
            print("CCCI: SIM2 PS", diagnostic, flush=True)
        self._last_ps_check = diagnostic
        lte = act == "7"
        csq = self.read("AT+CSQ")
        rssi = int(csq[0]) if csq and csq[0].isdigit() else 99
        quality = (round(rssi * 100 / 31), True) if 0 <= rssi <= 31 else (0, False)
        ip = ()
        if self.owns_context:
            if not self.active():
                self.release_context()
            else:
                ip = self.address()
        return State(True, sim, reg, attached, operator, lte, quality, ip, self.slot, utran,
                     attachable, self.owned_cid, self.data_port)

    def address(self, cid=None):
        cid = self.owned_cid if cid is None else cid
        require(cid == 0 or (cid == 1 and self.slot == 2), "unexpected context")
        try:
            return context(self.modem, cid)
        except ATError as exc:
            if not str(exc).startswith("модем отклонил "):
                self.desynced = True
            raise

    def definition(self, cid):
        rows = self.send("AT+CGDCONT?")
        require(all(len(r) >= 3 and r[0].isascii() and r[0].isdecimal()
                    and r[0] == str(int(r[0])) for r in rows), "invalid PDP definition")
        selected = [r for r in rows if r[0] == str(cid)]
        require(len(selected) <= 1, "duplicate CID")
        return selected[0] if selected else None

    def check_apn(self, *, prepare=False, allow_missing=False, cid=0):
        require(cid == 0 or (cid == 1 and self.slot == 2 and not prepare and not allow_missing),
                "invalid profile target")
        row = self.definition(cid)
        if row is None and allow_missing and self.slot == 2:
            return
        if row is None and prepare and self.slot == 2:
            # Создаём только отсутствующий CID. Даже пустой чужой профиль сохраняем.
            self.require_inactive()
            require(self.snapshot().home_data, "home network changed")
            require(self.definition(0) is None, "CID 0 changed")
            self.send(f'AT+CGDCONT=0,"IP","{APNS[2]}"')
            # После OK новый CID может быть ещё не виден. Повторяем только
            # чтение своего нового профиля, чужое определение не исправляем.
            for attempt in range(9):
                if attempt:
                    time.sleep(0.25)
                row = self.definition(0)
                if row is not None and (row[1] != "IP" or row[2]):
                    break
            self.require_inactive()
            require(self.snapshot().home_data, "home network changed")
        require(row is not None and row[1] in ("IPV4V6", "IP")
                and row[2].lower() == APNS[self.slot], "APN mismatch")

    def adopt(self):
        # Вызывается только для подтверждённого временного профиля NetworkManager.
        now = self.snapshot()
        require(now.home_data and self.active_cids() == {0}, "existing home context not confirmed")
        self.check_apn()
        return self.take_existing(0, self.address(0))

    def take_existing(self, cid, expected):
        # Чужой или изменившийся сеанс не отключаем при отказе передачи.
        self.data_port = self.session_port(cid)
        self.owned_cid = cid
        try:
            state = self.snapshot()
            require(state.ip == expected and state.home_data, "context transfer not confirmed")
            return state
        except Exception:
            self.release_context()
            raise

    def prepare_resume(self, cid):
        # Разовая передача сеанса при обновлении адаптера. Пока пользователь
        # не нажал плитку, адрес не публикуется, управление сеансом не принято.
        require((self.slot, cid) in DATA_CONTEXTS and self.snapshot().home_data
                and not self.owns_context and self.active_cids() == {cid}, "no eligible context")
        self.check_apn(cid=cid)
        self.resume = (self.slot, cid, self.address(cid))

    def _send_numeric(self, command, timeout=4):
        # CMEE действует на весь AT-канал. Включаем числовые ошибки на одну команду.
        mode = self.send("AT+CMEE?")
        require(mode in ([["0"]], [["1"]], [["2"]]), "unknown CMEE mode")
        change = mode != [["1"]]
        if change:
            self.send("AT+CMEE=1")
        try:
            if change:
                require(self.send("AT+CMEE?") == [["1"]], "numeric CMEE not confirmed")
            self.send(command, timeout)
        finally:
            # После тайм-аута нельзя принять поздний ответ за подтверждение возврата.
            if change and not self.desynced:
                self.send("AT+CMEE=" + mode[0][0])
                require(self.send("AT+CMEE?") == mode, "CMEE restore not confirmed")

    def allow_data(self, *, before_attach=None):
        if before_attach:
            # Проверяем заново и после возврата с AT-канала другой карты при 4117.
            self.require_inactive()
            self.check_apn(allow_missing=True)
            state = self.snapshot()
            require(state.slot == 2 and (state.attachable or state.home_data),
                    "home network changed before data permission")
            # Повтор после 4117 тоже не должен расширять разрешение на ходу.
            require(state.reg != 4 or before_attach.reg == 4, "packet status changed")
        self._send_numeric("AT+EDALLOW=1")

    def wait_for_attach(self, previous_denial):
        # Разрешение EDALLOW может само запустить регистрацию и смену 3G на LTE.
        # CGATT используем только для чтения, OK от EDALLOW не подтверждает сеть.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = self.snapshot()
            # Старый отказ от CGATT может сохраняться до смены состояния.
            # Ждём только чтением. Новый отказ завершает попытку сразу.
            require(state.sim and state.slot == 2 and state.reg != 5
                    and (state.reg != 3 or (previous_denial and state.attachable)),
                    "packet registration denied or SIM changed")
            previous_denial = state.reg == 3
            require(not state.operator or state.operator.strip().casefold() in MEGAFON,
                    "operator changed during attach")
            if state.home_data and time.monotonic() < deadline:
                self.require_inactive()
                return
            time.sleep(0.5)
        raise Unavailable("packet registration timed out after EDALLOW")

    def connect(self, options):
        validate_options(options, APNS[self.slot])
        now = self.snapshot()
        require(now.home_data or now.attachable, "home mobile network required")
        if now.ip:
            return now
        active = self.active_cids()
        require(not active or (self.resume and self.slot == self.resume[0]
                               and active == {self.resume[1]} and now.home_data), "CID already in use")
        require(consume_request(self.slot, manual_only=now.reg == 4), "manual data request required")
        resume, self.resume = self.resume, None
        if active:
            _, cid, expected = resume
            self.check_apn(cid=cid)
            require(self.address(cid) == expected, "context changed before transfer")
            return self.take_existing(cid, expected)
        if now.attachable:
            self.allow_data(before_attach=now)
            self.wait_for_attach(previous_denial=now.reg == 3)
        self.check_apn(prepare=True)
        if not now.attachable:
            self.allow_data()
        # Последний параметр EAPNACT задаёт индекс профиля. Номер
        # активированного контекста на SIM 2 может отличаться от него.
        self.require_inactive()
        self.send(f'AT+EAPNACT=1,"{APNS[self.slot]}","default",0', 30)
        try:
            for _ in range(10):
                active = self.active_cids()
                if active:
                    require(len(active) == 1, "unexpected active contexts")
                    cid, = active
                    require((self.slot, cid) in DATA_CONTEXTS, "unexpected active context")
                    self.check_apn(cid=cid)
                    self.owned_cid = cid
                    expected = self.address(cid)
                    self.data_port = self.session_port(cid)
                    state = self.snapshot()
                    require(state.ip == expected and state.home_data,
                            "context changed during interface lookup")
                    return state
                time.sleep(0.3)
            raise Unavailable("no active data context")
        except Exception:
            # Не публикуем непроверенный сеанс при следующем опросе, даже
            # если профиль успел измениться и откат теперь запрещён.
            try:
                if self.owns_context and not self.desynced:
                    self.disconnect()
            finally:
                self.release_context()
            raise

    def disconnect_confirmed(self):
        active = self.active_cids(fresh=True)
        require(active <= {self.owned_cid}, "unexpected context during disconnect")
        return not active

    def disconnect(self):
        if self.owns_context and self.active():
            # Обычное завершение default PDN по deactivateDataCall Xiaomi.
            self.check_apn(cid=self.owned_cid)
            # При отказе первого чтения IPv4 для нового CID 0 МТС
            # остаётся прежний путь отката по подтверждённому APN.
            if self.slot == 2 or self.data_port is not None:
                self.address()
            rejected = None
            try:
                self.send(f"AT+EAPNACT=0,{self.owned_cid},1", 20)
            except ATError as exc:
                if self.desynced:
                    raise
                rejected = exc
            # На P89 контекст может закрыться и при ERROR. Команду не повторяем.
            # После отказа нужны две последовательные проверки на своей SIM.
            inactive = 0
            for attempt in range(10):
                if attempt:
                    time.sleep(0.3)
                inactive = inactive + 1 if self.disconnect_confirmed() else 0
                if inactive >= (2 if rejected else 1):
                    if rejected:
                        print("CCCI: EAPNACT rejected, CID confirmed inactive twice", flush=True)
                    break
            else:
                if rejected:
                    raise rejected
                raise Unavailable("data context still active")
        self.release_context()
        return self.snapshot()

    def require_inactive(self):
        # Пустой ответ на CGACT? не подтверждает отсутствие чужих соединений.
        require(not self.active_cids(), "unknown or active PDN")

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
