#!/usr/bin/env python3
"""Запуск MD1 после чистой загрузки ядра. Телефон не перезагружается."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import stat
import time
import sys

FILES = ("fleur-md1-provider.ko", "fleur-ccci.ko", "fleur-md1-start.py",
         "fleur-lte-at.py", "run-lte-session.py")


def verify_bundle(directory, release):
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("kernel") != release:
        raise RuntimeError("версия ядра не совпадает с комплектом")
    hashes = manifest.get("sha256", {})
    for name in FILES:
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if hashes.get(name) != digest:
            raise RuntimeError("контрольная сумма не совпадает: " + name)


def check_modules(module_root):
    for name in ("fleur_ccci", "fleur_md1_provider"):
        if (module_root / name).exists():
            raise RuntimeError("модуль уже загружен: " + name +
                               ". Требуется чистая загрузка ядра")


def wait_for_device(path, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if stat.S_ISCHR(os.stat(path).st_mode):
                return
        except FileNotFoundError:
            pass
        time.sleep(0.2)
    raise RuntimeError("устройство не появилось: " + path)


def run(args):
    subprocess.run([str(a) for a in args], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true", help="загрузить модули и запустить MD1")
    parser.add_argument("--activate", action="store_true", help="активировать PDP и настроить резервный маршрут")
    parser.add_argument("--auto-apn", action="store_true",
                        help="разрешить выбор пустого APN из базы Debian")
    args = parser.parse_args()
    if args.auto_apn and not args.activate:
        parser.error("--auto-apn требует --activate")
    if args.activate and not args.execute:
        parser.error("--activate требует --execute")
    directory = Path(__file__).resolve().parent
    try:
        verify_bundle(directory, os.uname().release)
        check_modules(Path("/sys/module"))
        if not args.execute:
            print("Комплект проверен. Для запуска нужен --execute.")
            return 0
        if os.geteuid() != 0:
            raise RuntimeError("для загрузки модулей нужен root")
        # Эти модули не выгружаются безопасно. При отказе оставляем их для диагностики.
        run(["insmod", directory / FILES[0]])
        run(["insmod", directory / FILES[1]])
        wait_for_device("/dev/ccci_ioctl0")
        run([sys.executable, directory / "fleur-md1-start.py", "--start",
             "--timeout", "90", "--device", "/dev/ccci_ioctl0"])
        wait_for_device("/dev/ttyC0")
        command = [sys.executable, directory / "fleur-lte-at.py",
                   "--port", "/dev/ttyC0", "--cid", "1"]
        if args.activate:
            command += ["--activate", "--verify-interface", "ccmni0",
                        "--configure-interface", "--default-fallback"]
            if args.auto_apn:
                command.append("--auto-apn")
        run(command)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
        print("LTE: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
