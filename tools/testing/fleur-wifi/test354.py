"""Сквозная проверка на ПК с кадром QEMU, подменой fastboot и PTY."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import os
from pathlib import Path
import pty
import shutil
import sys
import tempfile
import termios
import time

from collect352 import USB
from diagnose354 import diagnose
from ready352 import PINS, verify
from receive345 import valid


def require(condition):
    if not condition:
        raise RuntimeError("Нарушена последовательность v354")


archive, image, *legacy = map(Path, sys.argv[1:])
# Определяем версию по образу, чтобы для повторной проверки v408
# не требовалось держать все старые образы в одном каталоге.
digest = sha256(image.read_bytes()).hexdigest()
version, = [v for v, pin in PINS.items() if digest == pin]
protocol = version if version >= 375 else 351
mock = Path("fixture/fastboot").resolve(strict=True)
os.environ["PATH"] = f"{mock.parent}:/usr/bin:/bin"
require(shutil.which("fastboot") == str(mock))
frame = Path(f"received{protocol}.txt" if protocol != 351 else "received345.txt").read_bytes()
require(frame.startswith(f"MIEL{protocol} slot=B ".encode()))
if protocol >= 409:
    # У virt нет аппаратного снимка EMI. Контроль кадра и связи результата
    # probe с владельцем должен быть таким же строгим, как у приёмника.
    require(valid(frame.rstrip(b"\r\n")) and b" probe409=" in frame)
else:
    require(b"emi=snapshot" in frame)

with tempfile.TemporaryDirectory(dir=".") as tmp, ThreadPoolExecutor(1) as pool:
    work = Path(tmp).resolve()
    devices = work / "dev"
    devices.mkdir()
    port = work / "bus/usb/devices/1-2"
    port.mkdir(parents=True)
    (port / "serial").write_text("fixture353")
    trace = work / "trace"
    os.environ["TRACE"] = str(trace)
    bad = work / "wrong.img"
    damaged = bytearray(image.read_bytes())
    damaged[len(damaged) // 2] ^= 1
    bad.write_bytes(damaged)
    if legacy:
        # Формат кадра не доказывает, какой файл был загружен.
        try:
            verify(image.read_bytes(), b"")
        except ValueError as error:
            require("SHA-256" in str(error))
        else:
            raise RuntimeError("Новый образ принят как v351")

    def run(case, target, timeout):
        os.environ["CASE"] = case
        return diagnose(archive, target, "fixture353", work, timeout, work, devices, version=version)

    def reject(case, target, timeout, error):
        trace.unlink(missing_ok=True)
        try:
            run(case, target, timeout)
        except error:
            return
        raise RuntimeError(f"Пропущена ошибка {case}")

    for previous_image in legacy:
        reject("normal", previous_image, 1, ValueError)
        require(not trace.exists())
    reject("normal", bad, 1, ValueError)
    require(not trace.exists())
    reject("slot", image, 1, RuntimeError)
    require(trace.read_text().splitlines() == ["product", "is-userspace", "current-slot"])
    for case in ("failed_a", "exhausted", "drift"):
        reject(case, image, 1, RuntimeError)
    reject("normal", image, .05, TimeoutError)
    require(not list(work.glob(f"miel354-*/miel{protocol}-*")))

    def wait_for_acm():
        previous = set(work.glob("miel354-*"))
        future = pool.submit(run, "normal", image, 8)
        for _ in range(300):
            for folder in set(work.glob("miel354-*")) - previous:
                status = folder / "status.txt"
                if status.exists() and "V354_WAIT_ACM" in status.read_text():
                    return future
            time.sleep(.02)
        raise RuntimeError("Нет перехода к ACM")

    tty = work / "class/tty/ttyACM2"
    tty.mkdir(parents=True)
    master, slave = pty.openpty()
    number = os.fstat(slave).st_rdev
    (tty / "dev").write_text(f"{os.major(number)}:{os.minor(number)}")
    (devices / tty.name).symlink_to(os.ttyname(slave))

    def attach(parent):
        interface = parent / "interface"
        interface.mkdir(parents=True)
        for name, value in USB.items():
            (parent / name).write_text(value)
        (tty / "device").symlink_to(interface)

    rejected = wait_for_acm()
    attach(port.with_name("1-3"))
    require(isinstance(rejected.exception(timeout=5), RuntimeError))
    (tty / "device").unlink()
    accepted = wait_for_acm()
    (port / "serial").unlink()
    attach(port)
    for _ in range(200):
        if not termios.tcgetattr(slave)[3] & termios.ICANON:
            break
        time.sleep(.02)
    else:
        raise RuntimeError("Не открыт PTY")
    # Кадр v393 длиннее прежнего буфера приёма в 512 байт: разрыв в середине.
    os.write(master, frame[:200])
    time.sleep(.05)
    os.write(master, frame[200:])
    report = accepted.result(timeout=5)
    os.close(master)
    os.close(slave)
    require(report.read_bytes() == frame)
    status = (report.parent / "status.txt").read_text()
    require(f"sha256={PINS[version]} image=v{version}" in status)
    require(f"запуск v{version} " in status and f"protocol=MIEL{protocol}" in status)
    fields = [f"slot-{key}:{slot}" for slot in "ab"
              for key in ("successful", "unbootable", "retry-count")]
    require("V370_SLOTS_OK" in status and "priority-range:a=1-15" in status)
    require("slot-retry-count:b=2" in status and "priority-range:b=1-15" in status)
    require(trace.read_text().splitlines()[-22:] == [
        "product", "is-userspace", "current-slot", "unlocked", "slot-count",
        "has-slot:boot", "partition-size:boot_b", "version-bootloader", *fields, *fields, "is-userspace", "current-slot"])
    require(report.parent.stat().st_mode & 0o777 == 0o700)
    require(len(list(work.glob(f"miel354-*/miel{protocol}-*"))) == 1)
    require(all("fixture353" not in p.read_text() for p in work.glob("miel354-*/status.txt")))
print("V354_FLOW_OK image=blocked slot=blocked timeout=blocked wrong_port=blocked capture=1")
