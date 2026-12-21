"""Чтение одного проверенного отчёта из указанного последовательного порта."""
import hashlib
import os
import re
import select
import sys
import termios
import time
import tty


def valid(line):
    body, _, digest = line.partition(b" sha256=")
    if hashlib.sha256(body).hexdigest().encode() != digest:
        return False
    if body.startswith(b"MIEL381 "):
        # Поля одного снимка передаются вместе. Нестабильность не равна нулю.
        match = re.fullmatch(rb"MIEL381 (slot=B .+) passive=(?:unavailable|changed|"
                             rb"ok spm=[01]{2}:[01][0-9a-f] bus=[0145][0246]000:[0145][0246]000 "
                             rb"ccif_gated=[01] mcu_reset=[01] vcn18=[01]{3})", body)
        if not match:
            return False
        body = b"MIEL378 " + match[1]
    if body.startswith(b"MIEL378 "):
        if b" emi=snapshot " in body:
            match = re.fullmatch(rb"(MIEL378 .+ apc29=[0-9a-f:]+) control31="
                                 rb"(?:match|zero|mismatch|changed|invalid)( lock=.+)", body)
            if not match:
                return False
            body = match[1] + match[2]
        body = b"MIEL377" + body[7:]
    if body.startswith(b"MIEL377 "):
        # Дополнение обязательно только у полного снимка, порядок регионов фиксирован.
        if b" emi=snapshot " in body:
            pair = rb"[08]0[0-9a-f]{6}:00[0-9a-f]{6}"
            extra = (rb" r29=(?:exact:(?:matches|unexpected)|(?:zero|reversed|mismatch):unknown)"
                     + b"".join(b" apc" + key + b"=" + pair for key in (b"18", b"27", b"29")))
            match = re.fullmatch(rb"(MIEL377 .+ r18=[a-z:]+)" + extra + rb"( lock=.+)", body)
            if not match:
                return False
            body = match[1] + match[2]
        body = b"MIEL375" + body[7:]
    if body.startswith(b"MIEL375 "):
        # Нельзя смешивать данные разных снимков или принимать половину пары.
        match = re.fullmatch(rb"MIEL375 (slot=B .+) (?:wdt_mode=unknown wdt_length=unknown|"
                             rb"wdt_mode=[0-9a-f]{8} wdt_length=[0-9a-f]{8})", body)
        if not match:
            return False
        body = b"MIEL351 " + match[1]
    if body.startswith(b"MIEL348 "):
        if body.endswith(b" stop=gps-owner-absent"):
            return bool(re.fullmatch(rb"MIEL348 slot=B errno=61 wmt=1 log=1 emi=unread r27=unknown r18=unknown lock=unknown gps_dt=(absent|[01]{2}) gps=unknown dma=unknown stop=gps-owner-absent", body))
        body = b"MIEL347" + body[7:]
    common = rb" slot=B errno=(missing|1|13|16|19|61|116) wmt=[01] log=[01]"
    extended = (rb" emi=unread gps_dt=(unknown|absent|[01]{2}) gps=unknown dma=unknown"
                rb" stop=(unknown|no-result|board-or-resources|busy|stale|denied|no-data|"
                rb"gps-provider-absent|read-not-requested)")
    region = rb"(?:exact:(?:matches|unexpected)|(?:zero|reversed|mismatch):unknown)"
    # Наблюдатель v351 не собирает сведения об узле GPS.
    observation = body.startswith(b"MIEL351 ")
    if observation and b" gps_dt=unknown gps=unknown dma=unknown " not in body:
        return False
    gps_dt = b"unknown" if observation else rb"(?:absent|[01]{2})"
    tail = rb" lock=unknown gps_dt=" + gps_dt + rb" gps=unknown dma=unknown stop="
    prefix = b"MIEL351" if observation else b"MIEL347"
    checked = prefix + rb" slot=B errno=13 wmt=1 log=1 emi="
    snapshot = (checked + rb"snapshot r27=" + region + rb" r18=" + region + tail
                + rb"(?:owner-lock-unverified|gps-conflict|profile-mismatch)")
    failed = (checked + rb"failed r27=unknown r18=unknown" + tail
              + rb"(?:changed|context-changed|service_echo|unsupported_or_error|firmware_error|"
                rb"out_of_dram|apc_format|offset_echo|command_echo)")
    unread = extended.replace(b"emi=unread", rb"emi=(?:unread|invalid) r27=unknown r18=unknown lock=unknown")
    return bool((re.fullmatch(snapshot, body) or re.fullmatch(failed, body)
                 or re.fullmatch(prefix + common + unread, body)
                 or re.fullmatch(b"MIEL345" + common, body)
                 or re.fullmatch(b"MIEL346" + common + extended, body)))


def receive(fd, timeout=30, prefix=b""):
    previous = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        deadline = time.monotonic() + timeout
        pending = b""
        while (left := deadline - time.monotonic()) > 0:
            if not select.select([fd], [], [], left)[0]:
                break
            data = os.read(fd, 512)
            if not data:
                raise EOFError("Порт закрыт")
            lines = (pending + data).split(b"\n")
            pending = lines.pop()[-512:]
            for line in lines:
                line = line.removesuffix(b"\r")
                if line.startswith(prefix) and valid(line):
                    return line
        raise TimeoutError("За отведённое время корректный отчёт не получен")
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, previous)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("receive345.py PORT OUTPUT")
    os.umask(0o077)
    with open(sys.argv[1], "rb", buffering=0) as port:
        frame = receive(port.fileno())
    with open(sys.argv[2], "xb") as output:
        output.write(frame + b"\n")
    print(frame.decode("ascii"))
