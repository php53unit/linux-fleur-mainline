#!/usr/bin/env python3
"""Проверка регистрации и PDP-контекста через AT-порт CCCI."""
import argparse
import csv
import fcntl
import ipaddress
import json
import re
import subprocess
import os
import select
import sys
import termios
import time
import tty
import xml.etree.ElementTree as ET


class ModemError(Exception):
    def __init__(self, message, code=None, family=None):
        super().__init__(message)
        self.code = code
        self.family = family


class AT:
    def __init__(self, fd):
        self.fd = fd
        self.pending = bytearray()

    def command(self, command, prefix, timeout=15):
        return self._exchange(command, prefix, timeout)

    def confirmed_query(self, command, prefix, timeout=4):
        if command not in ("AT+ESUO?", "AT+CGACT?", "AT+CLCC", "AT+CCWA?"):
            raise ValueError("unexpected disconnect query")
        return self._exchange(command, prefix, timeout, fresh=True,
                              allow_empty=command in ("AT+CLCC", "AT+CCWA?"))

    def confirmed_voice_command(self, command, timeout=None):
        # Номер уже проверен вызывающим кодом. Эхо отделяет ответ от позднего OK.
        if command not in ("ATA", "AT+CHUP") and not re.fullmatch(
                r"ATD\+?[0-9]{1,20};|AT\+VTS=[0-9A-D*#]", command):
            raise ValueError("unexpected voice command")
        if timeout is None:
            timeout = 60 if command.startswith("ATD") else 15
        return self._exchange(command, "\0", timeout, fresh=True, allow_empty=True,
                              voice=True)

    def pdn_interface(self, cid):
        if type(cid) is not int or cid not in (0, 1):
            raise ValueError("unsupported CID")
        # В P89 на обычном ttyC0 приходит EAPNINFO без завершающего OK.
        # Принимаем событие только после эха и отдельно проверяем границы
        # следующего ответа CGACT. Поздний OK от другой команды не подходит.
        event, = self._exchange(f'AT+EPDN={cid},"ifst",4', "+EAPNINFO:", 5, framed=True)
        rows = self._exchange("AT+CGACT?", "+CGACT:", 4, framed=True)
        info = fields(event)
        if (len(info) != 10 or info[:4] != ["EPDN", "at", str(cid), "4"]
                or info[4].lower() not in ("ipv4", "ipv4v6") or info[6] != "4"
                or not re.fullmatch(r"0|[1-9][0-9]?", info[5])
                or not all(re.fullmatch(r"[0-9a-fA-F]{1,8}", v) for v in info[7:])):
            raise ValueError("unconfirmed EPDN interface")
        return int(info[5]), [fields(line) for line in rows]

    def _exchange(self, command, prefix, timeout, *, framed=False, fresh=False,
                  allow_empty=False, voice=False):
        # AT-порт возвращает строки частями, включая незапрошенные события.
        data = memoryview((command + "\r").encode("ascii"))
        deadline = time.monotonic() + timeout
        while data:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise ModemError("тайм-аут записи AT")
            # На ttyC0 CCCI сообщает POLLOUT только при PORT_F_RX_FULLED.
            # Дескриптор открыт с O_NONBLOCK, поэтому сначала пробуем write.
            try:
                written = os.write(self.fd, data)
            except BlockingIOError:
                time.sleep(min(0.02, remaining))
                continue
            if not written:
                raise ModemError("AT-порт не принял данные")
            data = data[written:]
        lines = []
        echoed = False
        sms_body = False
        while time.monotonic() < deadline:
            while b"\n" in self.pending:
                raw, _, rest = self.pending.partition(b"\n")
                self.pending = bytearray(rest)
                line = raw.decode("ascii", "replace").strip()
                # После EAPNACT возможен лишний завершающий ответ.
                # Только для контрольных чтений отбрасываем хвост до своего эха.
                if fresh and not echoed and line != command:
                    continue
                if framed or fresh:
                    if line == command:
                        if echoed:
                            raise ModemError("повторное эхо AT")
                        echoed = True
                        continue
                    if framed and line.startswith(("+EPDN:", "+EAPNINFO:", "+CGACT:")):
                        if not echoed or not line.startswith(prefix):
                            raise ModemError("нарушен порядок ответа EPDN")
                    if line == "OK" and (not echoed or (not lines and not allow_empty)):
                        raise ModemError("неожиданный OK до данных запроса")
                if line == "OK":
                    return lines
                if line == "ERROR" or line.startswith(("+CME ERROR:", "+CMS ERROR:")):
                    # Сохраняем тип и числовой код ошибки без аргументов команды.
                    match = re.fullmatch(r"\+(CME|CMS) ERROR:\s*([0-9]{1,5})", line)
                    code = int(match.group(2)) if match else None
                    family = match.group(1) if match else None
                    raise ModemError("модем отклонил " + command.split("=")[0], code, family)
                if voice and line in ("NO CARRIER", "BUSY", "NO ANSWER", "NO DIALTONE"):
                    raise ModemError("модем отклонил голосовую команду")
                if line.startswith(prefix):
                    lines.append(line[len(prefix):].strip())
                    if framed and prefix == "+EAPNINFO:":
                        return lines
                    sms_body = command == "AT+CMGL=0" and prefix == "+CMGL:"
                elif sms_body and re.fullmatch(r"[0-9a-fA-F]{2,512}", line):
                    # Уведомления +CMTI между заголовком и PDU не являются телом.
                    lines[-1] += "," + line
                    sms_body = False
            if len(self.pending) > 65536:
                raise ModemError("слишком длинный ответ модема")
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([self.fd], [], [], remaining)[0]:
                break
            chunk = os.read(self.fd, 4096)
            if not chunk:
                raise ModemError("AT-порт закрыт")
            self.pending.extend(chunk)
        raise ModemError("тайм-аут ответа " + command.split("=")[0])


def fields(line):
    return next(csv.reader([line], skipinitialspace=True))


def single(lines):
    if len(lines) != 1:
        raise ModemError("неоднозначный ответ модема")
    return fields(lines[0])


APN_DATABASE = "/usr/share/mobile-broadband-provider-info/apns-conf.xml"


def lookup_apn(path, operator):
    if not re.fullmatch(r"[0-9]{5,6}", operator):
        raise ModemError("неизвестный код оператора")
    candidates = set()
    try:
        for _, entry in ET.iterparse(path, events=("end",)):
            if entry.tag != "apn":
                continue
            attrs = entry.attrib
            # Контексты с учётными данными или признаками MVNO выбираются вручную.
            restricted = ("user", "username", "password", "mvno_type", "mvno_match_data")
            if (any(key in attrs for key in restricted) or
                    attrs.get("carrier_enabled", "true").lower() == "false"):
                continue
            if attrs.get("mcc", "") + attrs.get("mnc", "") != operator:
                continue
            types = {v.strip().lower() for v in attrs.get("type", "").split(",")}
            if types != {""} and not types.intersection({"default", "internet"}):
                continue
            apn = attrs.get("apn", "")
            if re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]{0,98}[A-Za-z0-9])?", apn):
                candidates.add(apn)
            entry.clear()
    except (OSError, ET.ParseError) as exc:
        raise ModemError("не удалось прочитать базу APN") from exc
    if len(candidates) != 1:
        raise ModemError("в базе нет однозначного интернет-APN")
    return candidates.pop()


def numeric_operator(modem):
    current = single(modem.command("AT+COPS?", "+COPS:"))
    if len(current) < 3 or current[1] not in ("0", "1", "2"):
        raise ModemError("не удалось определить формат оператора")
    original = current[1]
    if original == "2":
        operator = current[2]
    else:
        modem.command("AT+COPS=3,2", "__unused__")
        try:
            numeric = single(modem.command("AT+COPS?", "+COPS:"))
            if len(numeric) < 3 or numeric[1] != "2":
                raise ModemError("модем не сообщил числовой код оператора")
            operator = numeric[2]
        finally:
            modem.command(f"AT+COPS=3,{original}", "__unused__")
    if not re.fullmatch(r"[0-9]{5,6}", operator):
        raise ModemError("неизвестный код оператора")
    return operator


def inspect(modem, cid, activate, auto_apn=False):
    modem.command("AT", "__unused__")
    sim = single(modem.command("AT+CPIN?", "+CPIN:"))[0]
    reg = single(modem.command("AT+CEREG?", "+CEREG:"))
    if len(reg) < 2 or not reg[1].isdigit():
        raise ModemError("неизвестный формат CEREG")
    registration = int(reg[1])
    contexts = [fields(x) for x in modem.command("AT+CGDCONT?", "+CGDCONT:")]
    configured = any(len(x) >= 3 and x[0] == str(cid) and bool(x[2]) for x in contexts)
    states = [fields(x) for x in modem.command("AT+CGACT?", "+CGACT:")]
    matches = [x[1] for x in states if len(x) >= 2 and x[0] == str(cid)]
    active = matches == ["1"]
    if activate and not active:
        if sim != "READY" or registration not in (1, 5):
            raise ModemError("SIM не готова или нет регистрации LTE")
        if not configured and auto_apn:
            if registration != 1:
                raise ModemError("автовыбор APN при роуминге запрещён")
            selected = [x for x in contexts if x and x[0] == str(cid)]
            if len(selected) > 1 or (selected and
                    (len(selected[0]) < 3 or selected[0][1] not in ("IP", "IPV6", "IPV4V6"))):
                raise ModemError("неизвестный формат PDP-контекста")
            pdp_type = selected[0][1] if selected else "IP"
            apn = lookup_apn(APN_DATABASE, numeric_operator(modem))
            modem.command(f'AT+CGDCONT={cid},"{pdp_type}","{apn}"', "__unused__")
            contexts = [fields(x) for x in modem.command("AT+CGDCONT?", "+CGDCONT:")]
            configured = any(len(x) >= 3 and x[0] == str(cid) and bool(x[2]) for x in contexts)
            states = [fields(x) for x in modem.command("AT+CGACT?", "+CGACT:")]
            matches = [x[1] for x in states if len(x) >= 2 and x[0] == str(cid)]
        if not configured or matches != ["0"]:
            raise ModemError("нет однозначного настроенного PDP-контекста")
        modem.command(f"AT+CGACT=1,{cid}", "__unused__", 60)
        states = [fields(x) for x in modem.command("AT+CGACT?", "+CGACT:")]
        active = [x[1] for x in states if len(x) >= 2 and x[0] == str(cid)] == ["1"]
        if not active:
            raise ModemError("модем не подтвердил активацию PDP")
    addresses = []
    if active:
        for line in modem.command(f"AT+CGPADDR={cid}", "+CGPADDR:"):
            parts = fields(line)
            if not parts or parts[0] != str(cid):
                continue
            for value in parts[1:]:
                try:
                    address = ipaddress.ip_address(value)
                    if not address.is_unspecified:
                        addresses.append(str(address))
                except ValueError:
                    pass
    return {"sim_ready": sim == "READY", "registration": registration,
            "registered": registration in (1, 5), "cid": cid,
            "apn_configured": configured, "active": active, "addresses": addresses}


def configure_interface(interface, modem_addresses, default_fallback=False):
    """Настроить отдельную таблицу для сокетов, привязанных к мобильному интерфейсу."""
    if not re.fullmatch(r"ccmni[0-9]+", interface):
        raise ModemError("настройка разрешена только для ccmni")
    addresses = list(dict.fromkeys(ipaddress.ip_address(a) for a in modem_addresses))
    if not addresses or any(a.is_unspecified or a.is_multicast for a in addresses):
        raise ModemError("нет допустимого IP модема")

    table, priority = "42010", "30990"
    undo = []

    def run(args):
        result = subprocess.run(["ip", *args], capture_output=True, text=True,
                                timeout=10, check=False)
        if result.returncode:
            raise ModemError("ошибка команды ip " + " ".join(args[:3]))
        return result.stdout

    def read(args):
        return json.loads(run(["-N", "-j", *args]))

    def rollback():
        errors = []
        for args in reversed(undo):
            try:
                run(args)
            except (ModemError, OSError, subprocess.TimeoutExpired) as exc:
                errors.append(str(exc))
        undo.clear()
        if errors:
            print("Ошибка отката: " + "; ".join(errors), file=sys.stderr)

    def change(args, reverse):
        run(args)
        undo.append(reverse)

    try:
        links = read(["link", "show", "dev", interface])
        if len(links) != 1:
            raise ModemError("мобильный интерфейс отсутствует")
        existing = read(["address", "show", "dev", interface])
        assigned = {ipaddress.ip_address(a["local"]) for dev in existing
                    for a in dev.get("addr_info", []) if "local" in a}
        families = sorted({a.version for a in addresses})
        for family in families:
            rules = read([f"-{family}", "rule", "show"])
            routes = read([f"-{family}", "route", "show", "table", "all"])
            if (any(str(r.get("table")) == table or str(r.get("priority")) == priority
                    for r in rules) or any(str(r.get("table")) == table for r in routes)):
                raise ModemError("таблица или приоритет мобильного маршрута заняты")
        if "UP" not in links[0].get("flags", []):
            change(["link", "set", "dev", interface, "up"],
                   ["link", "set", "dev", interface, "down"])
        for address in addresses:
            if address in assigned:
                continue
            family = f"-{address.version}"
            prefix = f"{address}/{address.max_prefixlen}"
            change([family, "address", "add", prefix, "dev", interface, "noprefixroute"],
                   [family, "address", "del", prefix, "dev", interface])
        for family in families:
            source = next(a for a in addresses if a.version == family)
            flag = f"-{family}"
            change([flag, "route", "add", "default", "dev", interface,
                    "src", str(source), "table", table],
                   [flag, "route", "del", "default", "dev", interface, "table", table])
            change([flag, "rule", "add", "priority", priority, "oif", interface,
                    "table", table],
                   [flag, "rule", "del", "priority", priority, "oif", interface,
                    "table", table])
            if default_fallback:
                defaults = read([flag, "route", "show", "table", "main", "default"])
                if not any(r.get("dev") == interface for r in defaults):
                    # Мобильный маршрут уступает всем существующим маршрутам по умолчанию.
                    metric = max([4096] + [int(r.get("metric", 0)) + 100 for r in defaults])
                    if metric > 0xffffffff:
                        raise ModemError("нет свободной метрики резервного маршрута")
                    change([flag, "route", "add", "default", "dev", interface,
                            "src", str(source), "metric", str(metric)],
                           [flag, "route", "del", "default", "dev", interface,
                            "metric", str(metric)])
    except (ModemError, OSError, ValueError, subprocess.TimeoutExpired):
        rollback()
        raise
    return rollback


def verify_network(interface, modem_addresses):
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,15}", interface):
        raise ModemError("некорректное имя интерфейса")
    if not modem_addresses:
        raise ModemError("модем не сообщил IP")

    def run(args, timeout=10):
        return subprocess.run(args, capture_output=True, text=True, timeout=timeout,
                              check=False)

    info = run(["ip", "-j", "address", "show", "dev", interface])
    if info.returncode:
        raise ModemError("мобильный интерфейс недоступен")
    assigned = {str(ipaddress.ip_address(a["local"]))
                for device in json.loads(info.stdout)
                for a in device.get("addr_info", []) if "local" in a}
    if not assigned.intersection(modem_addresses):
        raise ModemError("IP модема не назначен выбранному интерфейсу")
    gateways = []
    for family in ("-4", "-6"):
        routes = run(["ip", "-j", family, "route", "show", "dev", interface])
        if routes.returncode:
            raise ModemError("не удалось прочитать маршруты интерфейса")
        gateways.extend(r["gateway"] for r in json.loads(routes.stdout)
                        if r.get("dst") == "default" and "gateway" in r)
    gateway_ok = None
    if gateways:
        gateway_ok = all(run(["ping", "-n", "-I", interface, "-c", "1", "-W", "3",
                              gateway], timeout=5).returncode == 0
                         for gateway in dict.fromkeys(gateways))
    # Прокси и пользовательская конфигурация curl не должны менять путь проверки.
    https = run(["curl", "-q", "--noproxy", "*", "--interface", interface,
                 "--max-time", "15", "--silent", "--output", os.devnull,
                 "--write-out", "%{http_code}", "https://example.com/"], timeout=20)
    return {"interface": interface, "matching_addresses": sorted(assigned.intersection(modem_addresses)),
            "gateway_ping": gateway_ok,
            "https": https.returncode == 0 and https.stdout.startswith("2")}


def network_ok(result):
    return result["https"] and result["gateway_ping"] is not False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="AT-порт, например /dev/ttyC0")
    parser.add_argument("--cid", type=int, default=1)
    parser.add_argument("--activate", action="store_true", help="активировать существующий PDP-контекст")
    parser.add_argument("--auto-apn", action="store_true",
                        help="настроить пустой PDP по однозначному APN из базы Debian")
    parser.add_argument("--verify-interface", help="проверить IP и HTTPS через указанный мобильный интерфейс")
    parser.add_argument("--configure-interface", action="store_true",
                        help="настроить адреса и отдельную таблицу для проверки")
    parser.add_argument("--default-fallback", action="store_true",
                        help="добавить мобильный маршрут с низким приоритетом")
    args = parser.parse_args()
    if args.auto_apn and not args.activate:
        parser.error("--auto-apn требует --activate")
    if args.configure_interface and not args.verify_interface:
        parser.error("--configure-interface требует --verify-interface")
    if args.default_fallback and not args.configure_interface:
        parser.error("--default-fallback требует --configure-interface")
    if not 1 <= args.cid <= 16:
        parser.error("CID должен быть от 1 до 16")
    try:
        fd = os.open(args.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            # CCCI создаёт char device, обычные tty требуют настройки режима.
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            original = termios.tcgetattr(fd) if os.isatty(fd) else None
            try:
                if original is not None:
                    tty.setraw(fd, termios.TCSANOW)
                result = inspect(AT(fd), args.cid, args.activate, args.auto_apn)
            finally:
                if original is not None:
                    termios.tcsetattr(fd, termios.TCSANOW, original)
        finally:
            os.close(fd)
        if args.verify_interface:
            if not result["registered"] or not result["active"]:
                raise ModemError("нет регистрации или активного PDP")
            rollback = None
            if args.configure_interface:
                rollback = configure_interface(args.verify_interface, result["addresses"], args.default_fallback)
            try:
                result["network"] = verify_network(args.verify_interface, result["addresses"])
                if rollback and not network_ok(result["network"]):
                    rollback()
            except (OSError, ValueError, ModemError, subprocess.TimeoutExpired):
                if rollback:
                    rollback()
                raise
        print(json.dumps(result, ensure_ascii=False))
        if args.verify_interface and not network_ok(result["network"]):
            return 1
    except (OSError, ModemError, IndexError, csv.Error, ValueError,
            subprocess.TimeoutExpired) as exc:
        print("Ошибка: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
