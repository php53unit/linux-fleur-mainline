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


class ModemError(Exception):
    pass


class AT:
    def __init__(self, fd):
        self.fd = fd
        self.pending = bytearray()

    def command(self, command, prefix, timeout=15):
        # AT-порт возвращает строки частями, включая незапрошенные события.
        data = memoryview((command + "\r").encode("ascii"))
        deadline = time.monotonic() + timeout
        while data:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([], [self.fd], [], remaining)[1]:
                raise ModemError("тайм-аут записи AT")
            data = data[os.write(self.fd, data):]
        lines = []
        while time.monotonic() < deadline:
            while b"\n" in self.pending:
                raw, _, rest = self.pending.partition(b"\n")
                self.pending = bytearray(rest)
                line = raw.decode("ascii", "replace").strip()
                if line == "OK":
                    return lines
                if line == "ERROR" or line.startswith(("+CME ERROR:", "+CMS ERROR:")):
                    raise ModemError("модем отклонил " + command.split("=")[0])
                if line.startswith(prefix):
                    lines.append(line[len(prefix):].strip())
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


def inspect(modem, cid, activate):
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
    routes = run(["ip", "-j", "route", "show", "dev", interface])
    if routes.returncode:
        raise ModemError("не удалось прочитать маршруты интерфейса")
    gateways = [r["gateway"] for r in json.loads(routes.stdout)
                if r.get("dst") == "default" and "gateway" in r]
    gateway_ok = None
    if gateways:
        gateway_ok = run(["ping", "-n", "-I", interface, "-c", "1", "-W", "3",
                          gateways[0]], timeout=5).returncode == 0
    # Прокси и пользовательская конфигурация curl не должны менять путь проверки.
    https = run(["curl", "-q", "--noproxy", "*", "--interface", interface,
                 "--max-time", "15", "--silent", "--output", os.devnull,
                 "--write-out", "%{http_code}", "https://example.com/"], timeout=20)
    return {"interface": interface, "matching_addresses": sorted(assigned.intersection(modem_addresses)),
            "gateway_ping": gateway_ok,
            "https": https.returncode == 0 and https.stdout.startswith("2")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="AT-порт, например /dev/ttyC0")
    parser.add_argument("--cid", type=int, default=1)
    parser.add_argument("--activate", action="store_true", help="активировать существующий PDP-контекст")
    parser.add_argument("--verify-interface", help="проверить IP и HTTPS через указанный мобильный интерфейс")
    args = parser.parse_args()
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
                result = inspect(AT(fd), args.cid, args.activate)
            finally:
                if original is not None:
                    termios.tcsetattr(fd, termios.TCSANOW, original)
        finally:
            os.close(fd)
        if args.verify_interface:
            if not result["registered"] or not result["active"]:
                raise ModemError("нет регистрации или активного PDP")
            result["network"] = verify_network(args.verify_interface, result["addresses"])
        print(json.dumps(result, ensure_ascii=False))
        if args.verify_interface and not result["network"]["https"]:
            return 1
    except (OSError, ModemError, IndexError, csv.Error, ValueError,
            subprocess.TimeoutExpired) as exc:
        print("Ошибка: " + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
