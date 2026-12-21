"""Проверка v351, v367, v373, v375, v377, v378, v381, v383, v384, v385, v386, v387, v388, v389, v390, v391, v392, v393, v394, v395, v396, v397, v398, v399, v400, v401, v402, v403 или v404, опрос Fastboot и ожидание отчёта на том же USB-порту."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile
import termios

from collect352 import collect, discover
from ready352 import PINS, verify

ARCHIVE = {
    "files/boot-b-v65-wifi.img": "22a1fd08681745e631426f8e9efe0edb9058e342f975370137afb84de0af7e26",
    "rollback/boot-b-v52-wifi.img": "1968e86b99c9f2c65900cd0446cfe9f0e0ccb4f7d8bc5dae90fde84f79e098bc",
    "rollback/boot-b-v53-wifi.img": "bd44464c7b3ec19c4f1859d97fc5c85f4d65b9ef826b7529c849e347621a8ff5",
}


def images(archive, image, version=351):
    for name, digest in ARCHIVE.items():
        data = (archive / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Не совпадает SHA-256 {name}")
        if name.startswith("files/"):
            base = data
    verify(image.read_bytes(), base, version)


def location(bus, serial):
    # После смены режима номер устройства изменяется, путь порта сохраняется.
    matches = set()
    for entry in bus.glob("[0-9]*-*/serial"):
        try:
            if entry.read_text().strip() == serial:
                matches.add(entry.parent.resolve(strict=True))
        except FileNotFoundError:
            continue
    if len(matches) != 1:
        raise RuntimeError("Не найден единственный USB-порт указанного устройства")
    return matches.pop()


def diagnose(archive, image, serial, reports, timeout=180, sysfs=Path("/sys"), devices=Path("/dev"),
             *, version=351):
    if timeout <= 0 or not serial:
        raise ValueError("Нужны серийный номер и положительный тайм-аут")
    session = Path(tempfile.mkdtemp(prefix="miel354-", dir=reports))
    print(session, flush=True)
    bus, tty = sysfs / "bus/usb/devices", sysfs / "class/tty"
    with (session / "status.txt").open("x", encoding="utf-8") as status:
        def log(message):
            print(message, file=status, flush=True)
            print(message, flush=True)

        try:
            images(archive, image, version)
            log(f"V354_IMAGE_OK sha256={PINS[version]} image=v{version}")
            if discover(tty):
                raise RuntimeError("ACM уже присутствует до проверки Fastboot")
            port = location(bus, serial)
            result = subprocess.run(["sh", str(Path(__file__).with_name("fastboot353.sh")), serial],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            log(result.stdout.strip())
            if result.returncode or not result.stdout.endswith("V370_SLOTS_OK\nV353_GETVAR_OK\n"):
                raise RuntimeError("Профиль Fastboot не подтверждён")
            if location(bus, serial) != port or discover(tty):
                raise RuntimeError("Устройство изменилось во время проверки")
            log(f"V354_WAIT_ACM Ожидается внешний запуск v{version} на том же USB-порту")
            protocol = version if version in (375, 377, 378, 381, 383, 384, 385, 386, 387, 388, 389, 390, 391, 392, 393, 394, 395, 396, 397, 398, 399, 400, 401, 402, 403, 404, 405, 406) else 351
            report = collect(session, timeout, tty, devices, port, protocol=protocol)
            log(f"V354_CAPTURE_OK file={report.name} protocol=MIEL{protocol}")
            return report
        except (OSError, ValueError, RuntimeError, termios.error) as exc:
            log(f"V354_STOP {exc}")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive65", type=Path)
    parser.add_argument("image", type=Path)
    parser.add_argument("serial")
    parser.add_argument("reports", type=Path)
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--image-version", type=int, choices=PINS, default=351)
    args = parser.parse_args()
    try:
        frame = diagnose(args.archive65, args.image, args.serial, args.reports, args.timeout, version=args.image_version)
    except (OSError, ValueError, RuntimeError, termios.error) as error:
        parser.exit(1, f"{error}\n")
    print(frame.read_text().strip())
