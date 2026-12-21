"""Локальная проверка конкретного артефакта v351. Доступ к устройству не нужен."""
import gzip
import hashlib
from pathlib import Path
import subprocess
import sys

from boot352 import entries, unpack

PIN = "acfd95ba64c2b8e11c39710424e21d302e78550ad6a95e03a4d2f8cf0d9cb2f6"


def verify(image, base):
    if hashlib.sha256(image).hexdigest() != PIN:
        raise ValueError("Не совпадает SHA-256 проверяемого образа v351")
    kernel, ram, dt = unpack(image)
    old_kernel, _, old_dt = unpack(base)
    if kernel != old_kernel or dt != old_dt or image[64:576] != base[64:576]:
        raise ValueError("Изменены ядро, DTB или параметры загрузки")
    files, _ = entries(gzip.decompress(ram))
    for name in ("init", "diag344", "report345", "usb-diag"):
        if not files[name][0][1] & 0o100:
            raise ValueError(name)
        subprocess.run(["dash", "-n"], input=files[name][1], check=True)
    for name in ("init", "diag344", "report345"):
        if b"androidboot.slot_suffix=_b" not in files[name][1] or b"n==1" not in files[name][1]:
            raise ValueError(name)
    for name in ("miel-observe351.ko", "miel-wmt-memory.ko", "once344"):
        if files[name][1][:4] != b"\x7fELF":
            raise ValueError(name)
    if any(n.startswith(("guest", "model", "miel-gps", "miel-preflight")) for n in files):
        raise ValueError("Посторонний модуль")
    usb = files["usb-diag"][1]
    if not all(v in usb for v in (b"Miel v351 ACM", b"/run/frame345", b"/dev/ttyGS0")):
        raise ValueError("USB ACM")
    if any(v in usb + files["init"][1] for v in (b"/ssh-up", b"/handoff", b"/sd-root", b"ecm.usb0")):
        raise ValueError("Нарушен профиль RAM")
    return gzip.decompress(kernel), ram


if __name__ == "__main__":
    image, base = (Path(arg).read_bytes() for arg in sys.argv[1:])
    kernel, ram = verify(image, base)
    Path("Image344").write_bytes(kernel)
    Path("ram344.gz").write_bytes(ram)
    print(f"V352_IMAGE_OK bytes={len(image)} sha256={PIN}")
