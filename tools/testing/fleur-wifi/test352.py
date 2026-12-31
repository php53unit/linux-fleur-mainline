"""Гость даёт кадр, искусственное дерево sysfs и PTY заменяют USB на ПК."""
import hashlib
import os
from pathlib import Path
import pty
import sys
import tempfile
import termios
import time
from concurrent.futures import ThreadPoolExecutor

from collect352 import USB, collect, discover
from ready352 import verify


def require(condition):
    if not condition:
        raise RuntimeError("Ошибка проверки приёмника")


def wait_raw(fd):
    for _ in range(200):
        if not termios.tcgetattr(fd)[3] & termios.ICANON:
            return
        time.sleep(.02)
    raise TimeoutError("Порт не открылся")


try:
    verify(b"invalid", b"")
except ValueError:
    pass
else:
    raise RuntimeError("Принят чужой образ")

frame = Path("received345.txt").read_bytes()
protocol = 375 if sys.argv[1:] == ["375"] else 351
require(frame.startswith(f"MIEL{protocol} ".encode()) and b"emi=snapshot" in frame)
with tempfile.TemporaryDirectory(dir=".") as tmp, ThreadPoolExecutor(1) as pool:
    work = Path(tmp)
    root, dev, usb = work / "sys", work / "dev", work / "usb"
    interface = usb / "interface"
    interface.mkdir(parents=True)
    dev.mkdir()
    tty = root / "ttyACM0"
    tty.mkdir(parents=True)
    (tty / "device").symlink_to(interface.resolve())
    for name, value in USB.items():
        (usb / name).write_text(value)
    (usb / "product").write_text("Other")
    require(discover(root) is None)
    try:
        collect(work, .05, root, dev)
    except TimeoutError:
        pass
    else:
        raise RuntimeError("Принят чужой порт")

    def connect():
        master, slave = pty.openpty()
        number = os.fstat(slave).st_rdev
        (tty / "dev").write_text(f"{os.major(number)}:{os.minor(number)}")
        (dev / tty.name).symlink_to(os.ttyname(slave))
        return master, slave

    first, old = connect()
    future = pool.submit(collect, work, 10, root, dev, protocol=protocol)
    (usb / "product").write_text(USB["product"])
    wait_raw(old)
    os.write(first, frame[:16])
    (dev / tty.name).unlink()
    os.close(first)
    os.close(old)
    master, slave = connect()
    wait_raw(slave)
    # Старый корректный кадр и повреждённый новый должны быть пропущены.
    body = b"MIEL345 slot=B errno=19 wmt=1 log=1"
    os.write(master, body + b" sha256=" + hashlib.sha256(body).hexdigest().encode() + b"\n")
    os.write(master, frame.replace(b"wmt=1", b"wmt=0") + frame[:32])
    time.sleep(.03)
    os.write(master, frame[32:])
    result = future.result(timeout=5)
    require(result.read_bytes() == frame and result.stat().st_mode & 0o777 == 0o600)
    require(termios.tcgetattr(slave)[3] & termios.ICANON)
    (root / "ttyACM1").symlink_to(tty.resolve())
    try:
        discover(root)
    except RuntimeError:
        pass
    else:
        raise RuntimeError("Неоднозначный порт")
    os.close(master)
    os.close(slave)
print("V352_AUTO_OK reconnect=1 wrong_version=ignored damaged=ignored ambiguous=rejected")
