"""Локальная отправка SMS через единственного владельца AT-порта."""
from concurrent.futures import Future
import json
import os
import pwd
import re
import select
import socket
import struct
import threading
import time

from fleur_cellular import ATError, Unavailable, require
from fleur_submit_pdu import encode

SOCKET = "\0fleur-sms-submit-v1"
MAX_REQUEST = 8192


def peer_uid(sock):
    return struct.unpack("iII", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[1]


def receive(sock):
    data = bytearray()
    while len(data) <= MAX_REQUEST:
        chunk = sock.recv(min(1024, MAX_REQUEST + 1 - len(data)))
        if not chunk:
            break
        data.extend(chunk)
        if b"\n" in data:
            line, _, extra = data.partition(b"\n")
            if extra:
                raise ValueError("invalid request")
            return json.loads(line)
    raise ValueError("invalid request")


def reply(sock, value):
    sock.sendall(json.dumps(value, ensure_ascii=True).encode() + b"\n")


def exchange(modem, length, pdu):
    # После Ctrl-Z исход неизвестен до +CMGS и OK. Повторять автоматически нельзя.
    deadline = time.monotonic() + 60

    def write(data):
        while data:
            if time.monotonic() >= deadline:
                raise TimeoutError()
            try:
                n = os.write(modem.fd, data)
            except BlockingIOError:
                time.sleep(0.02)
                continue
            if not n:
                raise OSError()
            data = data[n:]

    def read():
        remaining = deadline - time.monotonic()
        if remaining <= 0 or not select.select([modem.fd], [], [], remaining)[0]:
            raise TimeoutError()
        chunk = os.read(modem.fd, 4096)
        if not chunk:
            raise OSError()
        modem.pending.extend(chunk)
        if len(modem.pending) > 65536:
            raise OSError()

    write(f"AT+CMGS={length}\r".encode())
    while True:
        raw = bytes(modem.pending)
        prompt = re.search(rb"(?:^|[\r\n])> ?", raw)
        if prompt:
            del modem.pending[:prompt.end()]
            break
        if b"ERROR" in raw:
            # Команда отклонена до ввода PDU.
            modem.pending.clear()
            return False
        if b"\n" in raw:
            _, _, rest = modem.pending.partition(b"\n")
            modem.pending = bytearray(rest)
        else:
            read()
    write(pdu.encode("ascii") + b"\x1a")
    reference = False
    while True:
        if b"\n" not in modem.pending:
            read()
            continue
        raw, _, rest = modem.pending.partition(b"\n")
        modem.pending = bytearray(rest)
        line = raw.strip()
        if re.fullmatch(rb"\+CMGS:\s*[0-9]{1,3}", line):
            reference = True
        elif line == b"OK":
            if not reference:
                raise OSError()
            return True
        elif line == b"ERROR" or line.startswith((b"+CMS ERROR:", b"+CME ERROR:")):
            return False


def send(radio, slot, number, body):
    parts = encode(number, body)
    require(type(slot) is int and slot in (1, 2), "invalid slot")
    radio.verify(radio.slot)
    require(radio.mask() == 3, "dual standby required")
    done = 0

    def transmit(target):
        nonlocal done
        require(radio.send("AT+CMGF?") == [["0"]], "PDU mode required")
        require(radio.read("AT+CPIN?") == ["READY"], "SIM unavailable")
        registered = radio.read("AT+CREG?")
        if len(registered) < 2 or registered[1] not in ("1", "5"):
            registered = radio.read("AT+CEREG?")
        require(len(registered) >= 2 and registered[1] in ("1", "5"), "not registered")
        for length, pdu in parts:
            try:
                radio.verify_channel(target)
            except (ATError, Unavailable):
                return {"state": "unknown" if done else "unavailable", "sent": done, "total": len(parts)}
            try:
                accepted = exchange(radio.modem, length, pdu)
            except (OSError, TimeoutError):
                radio.desynced = True
                return {"state": "unknown", "sent": done, "total": len(parts)}
            if not accepted:
                return {"state": "failed", "sent": done, "total": len(parts)}
            done += 1
        return {"state": "sent", "sent": done, "total": len(parts)}

    if slot == radio.slot:
        radio.verify_channel(slot)
        return transmit(slot)
    # Перенаправление AT при активной передаче данных не выполняется.
    try:
        radio.check_idle()
    except Unavailable:
        return {"state": "unavailable", "sent": 0, "total": len(parts)}
    with radio.peer_channel() as peer:
        require(peer == slot, "wrong SIM")
        return transmit(peer)


class Server:
    def __init__(self, dispatch):
        self.dispatch = dispatch
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.bind(SOCKET)
        self.sock.listen(4)
        self.sock.settimeout(1)
        self.closed = False

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()

    def close(self):
        self.closed = True
        self.sock.close()

    def run(self):
        uid = pwd.getpwnam("phosh").pw_uid
        while not self.closed:
            try:
                client, _ = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with client:
                client.settimeout(10)
                try:
                    if peer_uid(client) != uid:
                        continue
                    req = receive(client)
                    if not isinstance(req, dict) or set(req) != {"slot", "number", "body"}:
                        raise ValueError()
                    encode(req["number"], req["body"], reference=0)
                    require(type(req["slot"]) is int and req["slot"] in (1, 2), "invalid slot")
                    result = self.dispatch(req).result()
                    reply(client, result)
                except (ValueError, TypeError, UnicodeError, Unavailable):
                    try:
                        reply(client, {"state": "unavailable", "sent": 0, "total": 0})
                    except OSError:
                        pass
                except (OSError, TimeoutError):
                    pass
                except Exception:
                    try:
                        reply(client, {"state": "unknown", "sent": 0, "total": 0})
                    except OSError:
                        pass


def request(slot, number, body):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(700)
        sock.connect(SOCKET)
        if peer_uid(sock) != 0:
            raise OSError("untrusted service")
        reply(sock, {"slot": slot, "number": number, "body": body})
        result = receive(sock)
        if not isinstance(result, dict) or result.get("state") not in ("sent", "failed", "unknown", "unavailable"):
            raise OSError("invalid response")
        return result
