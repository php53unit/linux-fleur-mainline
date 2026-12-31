#!/usr/bin/env python3
"""Разовая проверка GSM 07.10 на ttyC0 Fleur. Только SIM 1, без PDP."""
import argparse
import os
import select
import sys
import time

from fleur_cellular import Radio, Unavailable, at, open_port, require
from fleur_slots import links_down

FLAG, SABM, UA, DISC, DM, UIH = 0xf9, 0x3f, 0x73, 0x53, 0x1f, 0xef
START = "AT+CMUX=0,0,5,512"
CLD, CLOSED = b"\xc3\x01", b"\xc1\x01"
PORT = 3  # pttycmd1 в таблице gsm0710muxd Fleur, не канал уведомлений.


def fcs(header):
    value = 255
    for byte in header:
        value ^= byte
        for _ in range(8):
            value = (value >> 1) ^ (0xe0 if value & 1 else 0)
    return value ^ 255


def frame(dlci, control, data=b"", response=False):
    n = len(data)
    require(0 <= dlci < 62 and n <= 512, "bad length/channel")
    size = bytes([2*n+1]) if n < 128 else bytes([(2*n) & 255, n >> 7])
    head = bytes([4*dlci + (1 if response else 3), control]) + size
    return bytes([FLAG]) + head + data + bytes([fcs(head), FLAG])


def pop_frame(buf):
    # У двух кадров может быть общий флаг. Внутри полезных данных 0xf9 допустим.
    while buf:
        if FLAG not in buf:
            buf.clear()
            return
        del buf[:buf.index(FLAG)]
        if len(buf) < 6:
            return
        if buf[1] == FLAG or not buf[1] & 1:
            del buf[0]
            continue
        n, pos = buf[3] >> 1, 4
        if not buf[3] & 1:
            n |= buf[4] << 7
            pos += 1
        if n > 512:
            del buf[0]
            continue
        end = pos + n
        if len(buf) < end + 2:
            return
        if buf[end + 1] != FLAG or fcs(buf[1:pos]) != buf[end]:
            del buf[0]
            continue
        msg = buf[1] >> 2, buf[2], bytes(buf[pos:end])
        del buf[:end + 1]
        return msg


class Link:
    def __init__(self, fd):
        self.fd = fd
        self.wire = bytearray()
        self.mode = "plain"
        self.opened = False

    def write(self, data):
        deadline = time.monotonic() + 2
        while data:
            require(time.monotonic() < deadline, "write timeout")
            try:
                sent = os.write(self.fd, data)
            except BlockingIOError:
                time.sleep(.02)
                continue
            require(sent > 0, "short write")
            data = data[sent:]

    def receive(self, deadline):
        delay = deadline - time.monotonic()
        if delay <= 0 or not select.select([self.fd], [], [], delay)[0]:
            raise TimeoutError()
        chunk = os.read(self.fd, 4096)
        require(chunk, "port closed")
        self.wire.extend(chunk)
        require(len(self.wire) < 65536, "rx limit")

    def enter(self):
        self.mode = "unknown"
        self.write(START.encode() + b"\r")
        deadline = time.monotonic() + 12
        while True:
            self.receive(deadline)
            while b"\n" in self.wire:
                line, _, self.wire = self.wire.partition(b"\n")
                line = bytes(line).strip()
                if line in (b"OK", b"+CMUX: READY"):
                    self.mode = "mux"
                    return True
                if line == b"ERROR" or line.startswith(b"+CME ERROR:"):
                    self.mode = "plain"
                    print("CMUX rejected", "busy" if line.endswith(b": 57") else "error")
                    return False

    def wait(self, dlci, control, deadline, payload=None):
        while time.monotonic() < deadline:
            msg = pop_frame(self.wire)
            if msg is None:
                self.receive(deadline)
                continue
            port, op, data = msg
            if port == dlci and op == control and (payload is None or payload == data):
                return data
            if port == dlci and op == DM:
                raise Unavailable("DLCI rejected")
            if op == DISC:
                self.write(frame(port, UA, response=True))
                if port == 0:
                    self.mode = "closing"
                    if payload == CLOSED:
                        return b""
                    raise Unavailable("peer disconnected")
            elif op == SABM:
                self.write(frame(port, UA if port in (0, PORT) else DM, response=True))
            elif port == 0 and op == UIH and data:
                # На MSC, TEST и FCON возвращаем ответ с очищенным C/R.
                if data[0] in (0xe3, 0x23, 0xa3):
                    self.write(frame(0, UIH, bytes([data[0] & ~2]) + data[1:]))
        raise TimeoutError()

    def open(self, port):
        for trial in range(3):
            self.write(frame(port, SABM))
            try:
                self.wait(port, UA, time.monotonic() + 1.5, b"")
                return
            except TimeoutError:
                if trial == 2:
                    raise

    def command(self, text, timeout=6):
        require(text in ("AT", "AT+CPIN?", "AT+CEREG?", "AT+CGATT?", "AT+COPS?",
                         "AT+CSQ", "AT+EFUN?", "AT+CFUN?", "AT+EOPS=0"), "command")
        self.write(frame(PORT, UIH, text.encode() + b"\r"))
        deadline = time.monotonic() + timeout
        buf = bytearray()
        rows = []
        prefix = text.rstrip("?")[2:] + ":"
        while True:
            buf.extend(self.wait(PORT, UIH, deadline))
            require(len(buf) < 8192, "line length")
            while b"\n" in buf:
                line, _, buf = buf.partition(b"\n")
                line = line.decode("ascii", "replace").strip()
                if line == "OK":
                    return rows
                if line == "ERROR" or line.startswith(("+CME ERROR:", "+CMS ERROR:")):
                    print(text, "busy" if line.endswith(": 57") else "error")
                    return []
                if line.startswith(prefix):
                    rows.append(at["fields"](line[len(prefix):].strip()))

    def close(self):
        if self.mode != "mux":
            return
        if self.opened:
            try:
                self.write(frame(PORT, DISC))
                self.wait(PORT, UA, time.monotonic() + 2, b"")
            except (TimeoutError, Unavailable):
                pass
        if self.mode == "mux":
            self.write(frame(0, UIH, CLD))
            self.wait(0, UIH, time.monotonic() + 4, CLOSED)
            self.mode = "closing"

    def session(self):
        if not self.enter():
            return False
        try:
            self.open(0)
            self.open(PORT)
            self.opened = True
            self.command("AT")
            require(self.command("AT+EFUN?") == [["1"]] and
                    self.command("AT+CFUN?") == [["1"]], "SIM 1 not selected")
            pin = self.command("AT+CPIN?") == [["READY"]]
            rows = self.command("AT+CEREG?")
            # Штатный выбор Xiaomi для обычной SIM. Не прерываем уже идущий поиск.
            if pin and len(rows) == 1 and rows[0][1:2] == ["0"]:
                self.command("AT+EOPS=0", 180)
                rows = self.command("AT+CEREG?")
            home = len(rows) == 1 and rows[0][1:2] == ["1"]
            attached = self.command("AT+CGATT?") == [["1"]]
            cops = self.command("AT+COPS?")
            lte = len(cops) == 1 and cops[0][3:4] == ["7"]
            print("DLCI3 SIM1 ready", pin, "home", home, "LTE", lte, "attached", attached)
            return pin and home and lte and attached
        finally:
            self.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sim1", required=True, action="store_true")
    parser.parse_args()
    fd = open_port()
    link = Link(fd)
    try:
        modem = at["AT"](fd)
        radio = Radio(modem)
        require(links_down() and not modem.command("AT+CLCC", "+CLCC:"), "busy")
        radio.require_inactive()
        require(radio.send("AT+EFUN?") == [["1"]] and radio.send("AT+CFUN?") == [["1"]],
                "SIM 1 only")
        require(not modem.pending, "pending input")
        try:
            link.session()
        except (OSError, Unavailable) as exc:
            print("CMUX", type(exc).__name__)
        require(link.mode in ("plain", "closing"), "no close confirmation")
        time.sleep(.8)
        # При неопределённом состоянии не отправляем текстовые команды в CMUX.
        modem.command("AT", "__unused__", timeout=5)
        require(radio.send("AT+EFUN?") == [["1"]] and radio.send("AT+CFUN?") == [["1"]],
                "no plain port confirmation")
        print("PLAIN_VERIFIED", flush=True)
        state = radio.snapshot()
        print("ttyC0 SIM1 ready", state.sim, "home", state.reg == 1,
              "LTE", state.lte, "attached", state.attached)
        return 0 if state.sim and state.reg == 1 and state.lte and state.attached else 1
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("stopped", type(exc).__name__)
        sys.exit(2)
