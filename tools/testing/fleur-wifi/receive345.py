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
    return bool(re.fullmatch(rb"MIEL345 slot=B errno=(missing|1|13|16|19|61|116) wmt=[01] log=[01]", body)
                and hashlib.sha256(body).hexdigest().encode() == digest)


def receive(fd, timeout=30):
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
            pending = lines.pop()[-256:]
            for line in lines:
                line = line.removesuffix(b"\r")
                if valid(line):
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
