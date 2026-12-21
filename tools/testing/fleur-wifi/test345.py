"""Передаём кадр гостя через PTY, включая обрыв и повреждение строки."""
import os
from pathlib import Path
import pty
import subprocess
import sys
import time
import termios

from receive345 import valid

frames = [line for line in Path("B.log").read_bytes().splitlines() if valid(line)]
if sys.argv[1:] == ["375"]:
    blocked, frame = frames
    assert b"stop=board-or-resources " in blocked
    assert frame.startswith(b"MIEL375 ") and b"emi=snapshot " in frame
    assert all(b"wdt_mode=unknown wdt_length=unknown " in line for line in frames)
elif sys.argv[1:] == ["351"]:
    blocked, frame = frames
    assert b"stop=board-or-resources " in blocked
    assert frame.startswith(b"MIEL351 ") and b"emi=snapshot " in frame
elif sys.argv[1:] == ["348"]:
    blocked, frame = frames
    assert b"stop=board-or-resources " in blocked and b"stop=gps-owner-absent " in frame
elif sys.argv[1:] == ["347"]:
    blocked, frame, failed = frames
    assert b"emi=unread " in blocked and b"stop=board-or-resources " in blocked
    assert b"emi=snapshot " in frame and b"emi=failed " in failed
else:
    frame, = frames
if sys.argv[1:] == ["346"]:
    assert frame.startswith(b"MIEL346 slot=B errno=19 wmt=1 log=1 emi=unread "
                            b"gps_dt=unknown gps=unknown dma=unknown stop=board-or-resources ")
elif not sys.argv[1:]:
    assert frame.startswith(b"MIEL345 slot=B errno=19 wmt=1 log=1 ")
bad = frame.replace(b"wmt=1", b"wmt=0")
assert not valid(bad)
master, slave = pty.openpty()
receiver = Path(__file__).with_name("receive345.py")
with subprocess.Popen([sys.executable, receiver, os.ttyname(slave), "received345.txt"]) as child:
    try:
        for _ in range(200):
            if not termios.tcgetattr(slave)[3] & termios.ICANON:
                break
            time.sleep(.01)
        else:
            raise RuntimeError("Порт не открыт")
        os.write(master, frame[15:] + b"\n" + bad + b"\n" + frame[:12])
        time.sleep(.03)
        os.write(master, frame[12:] + b"\r\n")
        assert child.wait(timeout=5) == 0
    finally:
        if child.poll() is None:
            child.kill()
assert Path("received345.txt").read_bytes() == frame + b"\n"
print("V" + frame[4:7].decode() + "_PTY_OK")
