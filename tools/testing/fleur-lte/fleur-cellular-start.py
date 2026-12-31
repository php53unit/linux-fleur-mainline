#!/usr/bin/python3
"""Один запуск MD1 по нажатию плитки. Данные модема остаются в tmpfs."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import subprocess
import sys
import tempfile
import time

# При возврате к предыдущему boot_b используется его исходный комплект.
BUNDLES = {
    "6.16.4-fleur": Path("/usr/local/lib/fleur-lte/boot"),
    "6.18.71-fleur": Path("/usr/local/lib/fleur-lte/boot-6.18.71-fleur"),
}
BASE = BUNDLES.get(os.uname().release)
RAM = Path("/run/fleur-md1")
STATUS = Path("/run/fleur-cellular-status")
ATTEMPT = RAM / "start-attempted"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=180)


def status(value):
    fd, name = tempfile.mkstemp(prefix=".fleur-cellular-", dir="/run")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(value + "\n")
            os.fchmod(f.fileno(), 0o644)
        os.replace(name, STATUS)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def tmpfs(path):
    result = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", str(path)],
                            capture_output=True, text=True, timeout=5)
    return result.returncode == 0 and result.stdout.strip() == "tmpfs"


def verify_tree():
    require(RAM.is_dir() and not RAM.is_symlink() and tmpfs(RAM), "нет данных в tmpfs")
    for path in (RAM, RAM / "fs"):
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
                "небезопасный каталог")
    manifest = RAM / "files.json"
    require(not manifest.is_symlink() and manifest.is_file()
            and digest(manifest) == (BASE / "ram-manifest.sha256").read_text().strip(),
            "манифест не совпал")
    info = manifest.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o077, "небезопасный манифест")
    entries = json.loads(manifest.read_text())
    require(type(entries) is dict and len(entries) == 463, "неверный манифест")
    found = set()
    for path in (RAM / "fs").rglob("*"):
        info = path.lstat()
        require(info.st_uid == os.geteuid() and not stat.S_ISLNK(info.st_mode), "небезопасный файл")
        if stat.S_ISDIR(info.st_mode):
            continue
        require(stat.S_ISREG(info.st_mode), "неверный тип файла")
        name = path.relative_to(RAM / "fs").as_posix()
        parts = PurePosixPath(name).parts
        require(len(parts) >= 2 and parts[0] in "ZXYV" and name in entries, "неверный путь")
        expected_hash, mode = entries[name]
        require(stat.S_IMODE(info.st_mode) == mode and digest(path) == expected_hash,
                "файл не совпал")
        found.add(name)
    require(found == set(entries), "набор файлов неполный")
    for name in "ZXYV":
        path = RAM / "fs" / name
        require(path.is_dir() and not path.is_symlink() and not path.stat().st_mode & 0o077,
                "небезопасный корень диска")


def verify_boot():
    require(os.geteuid() == 0, "нужен root")
    require(BASE is not None and BUNDLES.get(os.uname().release) == BASE, "другое ядро")
    compat = Path("/sys/firmware/devicetree/base/compatible").read_bytes().split(b"\0")
    require(compat[0] == b"xiaomi,miel" and b"mediatek,mt6781" in compat, "другая плата")
    for path in ("/proc/cmdline", "/sys/firmware/devicetree/base/chosen/bootargs"):
        args = Path(path).read_bytes().replace(b"\0", b" ").split()
        require(args.count(b"androidboot.slot_suffix=_b") == 1
                and b"androidboot.slot_suffix=_a" not in args, "не подтверждён слот B")
    source = subprocess.check_output(["findmnt", "-n", "-o", "SOURCE", "/"], text=True).strip()
    require(source.startswith("/dev/mmcblk"), "корень не на SD")
    hashes = json.loads((BASE / "modules.json").read_text())
    for name in ("fleur-md1-provider.ko", "fleur-ccci.ko", "fleur-md1-start.py"):
        require(digest(BASE / name) == hashes[name], "комплект модулей не совпал")


def wait_for(predicate, seconds):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(0.5)
    raise RuntimeError("истёк срок ожидания")


def md_ready():
    try:
        return Path("/sys/kernel/ccci/boot").read_text().startswith("md1:4 ")
    except OSError:
        return False


def running_bridge():
    # Пока адаптер создаёт объект модема, D-Bus может не успеть за один опрос.
    try:
        p = subprocess.run(["busctl", "--system", "get-property", "org.freedesktop.ModemManager1",
            "/org/freedesktop/ModemManager1/Modem/0", "org.freedesktop.ModemManager1.Modem",
            "Plugin"], capture_output=True, text=True, timeout=3)
    except subprocess.TimeoutExpired:
        return False
    return p.returncode == 0 and p.stdout.strip() == 's "fleur-ccci"'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify", action="store_true", help="проверить данные и создать маркер")
    parser.add_argument("--start", action="store_true", help="запросить один запуск")
    args = parser.parse_args()
    require(args.verify != args.start, "выберите один режим")
    if args.start and ATTEMPT.exists():
        # Повторное нажатие может подтвердить готовый адаптер, но не посылает START.
        try:
            verify_boot()
            require(md_ready() and running_bridge(), "MD1 или адаптер не готовы")
            status("ready")
            return 0
        except Exception:
            status("failed")
            print("Повторный START заблокирован", file=sys.stderr)
            return 1
    try:
        verify_boot()
        verify_tree()
    except Exception:
        if args.start:
            status("missing")
        print("Проверка комплекта MD1 не пройдена", file=sys.stderr)
        return 1
    if args.verify:
        marker = RAM / "verified"
        with marker.open("x") as f:
            f.write("fleur-md1-ram-v1\n")
        marker.chmod(0o600)
        print("Данные MD1 проверены")
        return 0
    try:
        require((RAM / "verified").read_text() == "fleur-md1-ram-v1\n", "нет маркера")
        require(not any((Path("/sys/module") / n).exists()
                        for n in ("fleur_ccci", "fleur_md1_provider")), "модули уже загружены")
        fd = os.open(ATTEMPT, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        status("starting")
        for name in ("fleur-md1-provider.ko", "fleur-ccci.ko"):
            result = command("insmod", str(BASE / name))
            require(result.returncode == 0, "загрузка модуля отклонена")
        wait_for(lambda: Path("/dev/ccci_ioctl0").exists() and Path("/dev/ccci_fs").exists()
                 and Path("/dev/ccci_rpc").exists(), 20)
        # FS и RPC должны открыть порты до первого START.
        def services_ready():
            for unit, script in (("fleur-ccci-fs", "fleur-ccci-fs-service.py"),
                                 ("fleur-ccci-rpc", "fleur-ccci-rpc-service.py")):
                p = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", unit],
                                   capture_output=True, text=True, timeout=3)
                try:
                    pid = int(p.stdout.strip())
                    if pid <= 1 or script.encode() not in Path(f"/proc/{pid}/cmdline").read_bytes():
                        return False
                except (ValueError, OSError):
                    return False
            return True
        wait_for(services_ready, 25)
        result = command(sys.executable, "-B", str(BASE / "fleur-md1-start.py"),
                         "--device", "/dev/ccci_ioctl0", "--start", "--miel-lwg", "--timeout", "90")
        require(result.returncode == 0, "запуск MD1 отклонён")
        wait_for(lambda: md_ready() and running_bridge(), 45)
        status("ready")
        print("MD1 и адаптер Cellular готовы")
        return 0
    except Exception:
        # Модули не выгружаем и START автоматически не повторяем.
        status("failed")
        print("Запуск MD1 не подтверждён. Повторный START заблокирован.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError):
        print("Проверка MD1 не пройдена", file=sys.stderr)
        sys.exit(1)
