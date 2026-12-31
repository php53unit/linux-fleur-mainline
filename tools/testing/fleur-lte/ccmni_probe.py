#!/usr/bin/env python3
"""Краткая проверка действующего CID 0 на Fleur без изменения модема."""
import contextlib
import csv
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import re
import runpy
import signal
import socket
import ssl
import struct
import subprocess
import sys

at = runpy.run_path(str(Path(__file__).with_name("fleur-lte-at.py")))
DEV = "ccmni0"
SITES = ("deb.debian.org", "ya.ru")
TIMEOUT = 8


def require(ok):
    if not ok:
        raise ValueError("проверка LTE не пройдена")


def ipv4(value):
    addr = ipaddress.IPv4Address(value)
    require(not (addr.is_unspecified or addr.is_loopback or addr.is_multicast or
                 addr.is_link_local or addr.is_reserved or addr.packed[0] == 0))
    return str(addr)


def context(modem, cid=0):
    require(type(cid) is int and cid in (0, 1))
    key = str(cid)
    modem.command("AT", "__unused__")
    states = [at["fields"](s) for s in modem.command("AT+CGACT?", "+CGACT:")]
    require([s for s in states if s and s[0] == key] == [[key, "1"]])
    if cid == 1:
        require([s for s in states if s and s[0] == "0"] == [["0", "0"]])
        require(all(len(s) == 2 and (s[0] == key or s[1] == "0") for s in states))
    ran = at["single"](modem.command(f'AT+EPDN={key},"ran"', "+EPDN:"))
    require(ran == [key, "ran", "1"])
    row = at["single"](modem.command(f"AT+CGPADDR={key}", "+CGPADDR:"))
    require(len(row) >= 2 and row[0] == key)
    source = ipv4(row[1])
    pdn = [at["fields"](s) for s in modem.command(f'AT+EPDN={key},"addr"', "+EPDN:")]
    require([r for r in pdn if r[:3] == [key, "addr", "1"]] == [[key, "addr", "1", source]])
    records = [at["fields"](s) for s in modem.command(f"AT+CGCONTRDP={key}", "+CGCONTRDP:")]
    # У двухстекового контекста своя строка для каждого семейства.
    records = [r for r in records if len(r) >= 6 and r[0] == key and
               r[5].count(".") == 3 and (not r[3] or r[3].split(".")[:4] == source.split("."))]
    require(len(records) == 1)
    apn = records[0][2].lower()
    require(apn == "internet" if cid == 1 else apn.split(".")[0] == "internet")
    dns = ipv4(records[0][5])
    require(dns != source)
    return source, dns


def ip(*args):
    result = subprocess.run(["ip", *args], capture_output=True, timeout=6)
    require(result.returncode == 0)
    return result.stdout


@contextlib.contextmanager
def preserve_rollback():
    # Не прерывать ip между изменением ядра и регистрацией обратной команды.
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGHUP, signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


def change(undo, forward, backward):
    with preserve_rollback():
        ip(*forward)
        undo.callback(ip, *backward)


@contextlib.contextmanager
def temporary_link(source):
    dev = ("dev", DEV)
    links = json.loads(ip("-j", "address", "show", *dev))
    require(len(links) == 1 and "UP" not in links[0]["flags"] and not links[0].get("addr_info"))
    require(not ip("-4", "route", "show", *dev))
    with contextlib.ExitStack() as undo:
        change(undo, ("link", "set", *dev, "up"), ("link", "set", *dev, "down"))
        change(undo, ("-4", "address", "add", source + "/32", *dev, "noprefixroute"),
               ("-4", "address", "del", source + "/32", *dev))
        yield


@contextlib.contextmanager
def host_route(source, dest):
    # Без IP_ADVANCED_ROUTER достаточно одного временного /32 на время запроса.
    require(source != dest)
    previous = json.loads(ip("-j", "-4", "route", "get", dest))
    require(len(previous) == 1 and previous[0].get("dev") == "wlan0" and
            previous[0].get("gateway") and previous[0]["gateway"] != dest)
    require(not ip("-4", "route", "show", "exact", dest + "/32"))
    args = (dest + "/32", "dev", DEV, "src", source)
    with contextlib.ExitStack() as undo:
        change(undo, ("-4", "route", "add", *args), ("-4", "route", "del", *args))
        current = json.loads(ip("-j", "-4", "route", "get", dest, "oif", DEV))
        require(len(current) == 1 and current[0]["dev"] == DEV and
                current[0]["prefsrc"] == source)
        yield


@contextlib.contextmanager
def connect(source, dest, port, kind=socket.SOCK_STREAM):
    with socket.socket(socket.AF_INET, kind) as stream:
        stream.settimeout(TIMEOUT)
        stream.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, DEV.encode() + b"\0")
        stream.bind((source, 0))
        stream.connect((dest, port))
        require(stream.getsockname()[0] == source)
        yield stream


def query(host):
    labels = b"".join(bytes([len(s)]) + s.encode("ascii") for s in host.split("."))
    return os.urandom(2) + struct.pack("!5H", 0x100, 1, 0, 0, 0) + labels + b"\0\0\1\0\1"


def dns_name(msg, pos):
    end, parts = None, []
    for _ in range(128):
        size = msg[pos]
        if size == 0:
            return b".".join(parts).lower(), end or pos + 1
        if size >= 192:
            end = end or pos + 2
            pos = (size & 63) * 256 + msg[pos + 1]
        else:
            require(size <= 63)
            parts.append(msg[pos + 1:pos + 1 + size])
            pos += 1 + size
    raise ValueError("DNS")


def answer(request, msg):
    ident, flags, questions, count = struct.unpack_from("!4H", msg)
    require(ident == int.from_bytes(request[:2], "big") and flags & 0xfa0f == 0x8000 and
            questions == 1 and msg[12:len(request)] == request[12:])
    host, _ = dns_name(request, 12)
    pos = len(request)
    for _ in range(count):
        owner, pos = dns_name(msg, pos)
        kind, group, _, size = struct.unpack_from("!HHIH", msg, pos)
        pos += 10
        require(pos + size <= len(msg))
        if owner == host and group == 1:
            if kind == 5:
                host, end = dns_name(msg, pos)
                require(end == pos + size)
            elif kind == 1 and size == 4:
                address = ipv4(msg[pos:pos + 4])
                require(ipaddress.IPv4Address(address).is_global)
                return address
        pos += size
    raise ValueError("DNS A")


def exact(stream, size):
    require(0 < size <= 4096)
    buf = bytearray()
    while len(buf) < size:
        part = stream.recv(size - len(buf))
        require(part)
        buf.extend(part)
    return bytes(buf)


def resolve(source, dns, host, tcp):
    request = query(host)
    with connect(source, dns, 53, socket.SOCK_STREAM if tcp else socket.SOCK_DGRAM) as stream:
        if tcp:
            stream.sendall(struct.pack("!H", len(request)) + request)
            msg = exact(stream, int.from_bytes(exact(stream, 2), "big"))
        else:
            stream.sendall(request)
            msg = stream.recv(4096)
        return answer(request, msg)


def https(source, dest, host, report):
    tls = ssl.create_default_context()
    report["phase"] = "tcp"
    with connect(source, dest, 443) as stream, stream.dup() as monitor:
        report["phase"] = "tls"
        try:
            with tls.wrap_socket(stream, server_hostname=host) as secured:
                report["tls"] = secured.version()
                report["phase"] = "http"
                secured.sendall(f"HEAD / HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                with secured.makefile("rb") as reader:
                    line = reader.readline(1024)
                match = re.fullmatch(rb"HTTP/1\.[01] ([0-9]{3}) [^\r\n]*\r\n", line)
                require(match)
                report["status"] = int(match[1])
                require(200 <= report["status"] < 300)
                report["phase"] = "verified"
        finally:
            # Смещения полей struct tcp_info из include/uapi/linux/tcp.h.
            data = monitor.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 160)
            report["unacked"] = struct.unpack_from("=I", data, 24)[0]
            report["retrans"] = struct.unpack_from("=I", data, 100)[0]
            if len(data) >= 160:
                report["rx_data_segments"] = struct.unpack_from("=I", data, 152)[0]


FAILURES = (OSError, IndexError, KeyError, ValueError, struct.error)


def site(source, dns, host, check=https):
    result = {"site": host, "phase": "dns"}
    dest = None
    with host_route(source, dns):
        for tcp, label in ((False, "dns_udp"), (True, "dns_tcp")):
            try:
                address = resolve(source, dns, host, tcp)
                dest = dest or address
                result[label] = True
            except FAILURES:
                result[label] = False
    if dest:
        with host_route(source, dest):
            try:
                check(source, dest, host, result)
            except FAILURES as exc:
                result["error"] = type(exc).__name__
    return result


def detect_portal(source, dest, host, report):
    report["phase"] = "connectivity"
    with connect(source, dest, 80) as stream, stream.makefile("rb") as reader:
        stream.sendall(f"GET /generate_204 HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
        match = re.fullmatch(rb"HTTP/1\.[01] ([0-9]{3}) [^\r\n]*\r\n", reader.readline(1024))
        require(match)
        report["status"] = int(match[1])
        if report["status"] != 302:
            return
        # Не открываем Location и не возвращаем в отчёт его содержимое.
        for _ in range(40):
            line = reader.readline(2048)
            if not line.strip():
                break
            require(line.endswith(b"\r\n"))
            field, sep, value = line.partition(b":")
            if sep and field.lower() == b"location":
                if value.strip() in (b"https://personal.mts.ru/internet",
                                    b"https://personal.mts.ru/internet/"):
                    report["phase"] = "mts_redirect"
                break


def diagnose(source, dns):
    sites = [site(source, dns, host) for host in SITES]
    result = {"interface": DEV, "cid": 0, "sites": sites, "access": "unverified"}
    if all(s["phase"] == "verified" for s in sites):
        result["access"] = "external_https"
    elif any(s["phase"] == "verified" for s in sites):
        result["access"] = "partial_https"
    else:
        checks = [site(source, dns, host, detect_portal)
                  for host in ("connectivitycheck.gstatic.com", "connect.rom.miui.com")]
        result["connectivity"] = checks
        if all(r["phase"] == "mts_redirect" for r in checks):
            result["access"] = "mts_redirect"
            result["operator"] = site(source, dns, "support.mts.ru")
    return result


def interrupt(signum, frame):
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, signal.SIG_IGN)
    raise KeyboardInterrupt


def main():
    for sig in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, interrupt)
    stage = "context"
    try:
        with open("/dev/ttyC0", "r+b", buffering=0,
                  opener=lambda name, flags: os.open(name, flags | os.O_NOCTTY | os.O_NONBLOCK)) as port:
            fcntl.flock(port, fcntl.LOCK_EX | fcntl.LOCK_NB)
            modem = at["AT"](port.fileno())
            source, dns = context(modem)
            stage = "link"
            with temporary_link(source):
                stage = "routes"
                result = diagnose(source, dns)
                stage = "rollback"
            stage = "recheck"
            require((source, dns) == context(modem))
        print(json.dumps(result))
        return 0 if result["access"] == "external_https" else 1
    except (*FAILURES, at["ModemError"], csv.Error, subprocess.TimeoutExpired,
            KeyboardInterrupt) as exc:
        print(json.dumps({"phase": stage, "error": type(exc).__name__}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
