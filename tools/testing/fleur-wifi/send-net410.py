"""Передача ключа WPA и приём результатов с диагностического USB телефона."""
import argparse
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import select
import stat
import sys
import time
import tty

from collect352 import discover
from receive345 import valid

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("password_file", type=Path)
parser.add_argument("usb_path", type=Path)
parser.add_argument("--sd", action="store_true")
args = parser.parse_args()
credential = None
deadline = time.monotonic() + 130
while time.monotonic() < deadline:
    port = discover(Path("/sys/class/tty"), args.usb_path)
    if port is not None:
        try:
            fd = os.open("/dev/" + port[0], os.O_RDWR | os.O_NOCTTY)
            break
        except (PermissionError, FileNotFoundError):
            pass
    time.sleep(0.1)
else:
    sys.exit("Диагностический USB-порт телефона недоступен")
try:
    info = os.fstat(fd)
    if not stat.S_ISCHR(info.st_mode) or info.st_rdev != port[1]:
        sys.exit("Устройство USB поменялось")
    tty.setraw(fd)
    pending = b""
    stages = []
    sent = False
    verified = False
    while time.monotonic() < deadline:
        if not select.select([fd], [], [], max(0, deadline - time.monotonic()))[0]:
            break
        data = os.read(fd, 1024)
        if not data:
            break
        lines = (pending + data).split(b"\n")
        pending = lines.pop()[-2048:]
        for line in lines:
            line = line.rstrip(b"\r")
            if not verified and line.startswith(b"MIEL410 ") and valid(line):
                verified = b" owner=wlan0:0:1 " in line
            if line == b"MNET410 READY" and not sent and verified:
                with args.password_file.open("rb") as handle:
                    credential = handle.read(67).removesuffix(b"\n").removesuffix(b"\r")
                if not 8 <= len(credential) <= 63 or not credential.isascii():
                    sys.exit("Файл должен содержать одну фразу WPA длиной 8–63 байта")
                psk = hashlib.pbkdf2_hmac("sha1", credential, b"Radio", 4096, 32)
                del credential
                prefix = f"SD410:{int(time.time())}:".encode() if args.sd else b"PSK410:"
                packet = prefix + psk.hex().encode() + b"\n"
                if os.write(fd, packet) != len(packet):
                    sys.exit("Неполная передача ключа по USB")
                print("MNET410 KEY sent", flush=True)
                del packet, psk
                sent = True
                continue
            if not sent:
                continue
            if re.fullmatch(rb"MNET410 (?:SSH (?:ok SHA256:[A-Za-z0-9+/]{43}|fail)|CLOCK [0-9]+|WEB [a-z-]+ [0-9]+ [0-9]{3}|EAPOL(?: [0-9]+){7}|STATE [A-Z0-9_]+|(?:BSS|CACHE) [0-9]+ [0-9]+ [0-9]+|LINK (?:yes|no|unknown))", line):
                print(line.decode(), flush=True)
                continue
            if re.fullmatch(rb"MNET410 REASON (start|association):(?:[A-Z_-]+|unknown)", line):
                print(line.decode(), flush=True)
                continue
            match = re.fullmatch(rb"MNET410 (WPA|DHCP|PING|HTTPS) (ok|fail)(?: ([0-9.]+) ([0-9.]+))?", line)
            if match is None:
                continue
            stage, result, ip, gateway = match.groups()
            if stage != (b"WPA", b"DHCP", b"PING", b"HTTPS")[len(stages)]:
                sys.exit("Нарушен порядок диагностики")
            if ip:
                if stage != b"DHCP" or result != b"ok":
                    sys.exit("Неверный формат DHCP")
                for addr in (ip, gateway):
                    ipaddress.IPv4Address(addr.decode())
            elif stage == b"DHCP" and result == b"ok":
                sys.exit("Нет адресов DHCP")
            print(line.decode(), flush=True)
            stages.append(result)
            if result == b"fail" and stage in (b"WPA", b"DHCP"):
                sys.exit(1)
            if stage == b"HTTPS":
                sys.exit(0 if stages == [b"ok"] * 4 else 1)
    sys.exit("Телефон не прислал полный отчёт о подключении")
finally:
    os.close(fd)
