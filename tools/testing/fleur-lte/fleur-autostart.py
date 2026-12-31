#!/usr/bin/python3
"""Запуск служб CCCI после подготовки проверенного сеанса MD1."""
import os
from pathlib import Path
import stat
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
ROOT = Path("/run/fleur-md1/fs")


def private_directory(path):
    try:
        info = path.lstat()
        return stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o077
    except OSError:
        return False


def verified_tree():
    try:
        marker = ROOT.parent / "verified"
        info = marker.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o077
                or not private_directory(ROOT.parent) or not private_directory(ROOT)
                or marker.read_text() != "fleur-md1-ram-v1\n"):
            return False
        if not all(private_directory(ROOT / d) for d in "ZXYV"):
            return False
        fs = subprocess.run(["findmnt", "-n", "-o", "FSTYPE", "-T", str(ROOT)],
                            capture_output=True, text=True, timeout=3)
        return fs.returncode == 0 and fs.stdout.strip() == "tmpfs"
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return False


def service_running(unit, script):
    try:
        pid = subprocess.run(["systemctl", "show", "-p", "MainPID", "--value", unit],
                             capture_output=True, text=True, timeout=3, check=True).stdout.strip()
        if not pid.isdecimal() or int(pid) <= 1:
            return False
        args = Path("/proc", pid, "cmdline").read_bytes().split(b"\0")
        return os.fsencode(str(BASE / script)) in args
    except (OSError, subprocess.SubprocessError):
        return False


def ready(mode):
    if mode == "fs":
        return Path("/dev/ccci_fs").exists() and verified_tree()
    if mode == "rpc":
        return Path("/dev/ccci_rpc").exists()
    if mode == "bridge":
        try:
            return (Path("/sys/kernel/ccci/boot").read_text().startswith("md1:4 ")
                    and Path("/dev/ttyC0").exists() and Path("/sys/class/net/ccmni0").is_dir()
                    and ready("fs") and ready("rpc")
                    and service_running("fleur-ccci-fs.service", "fleur-ccci-fs-service.py")
                    and service_running("fleur-ccci-rpc.service", "fleur-ccci-rpc-service.py"))
        except OSError:
            return False
    raise ValueError(mode)


def no_other_modems():
    try:
        result = subprocess.run(["mmcli", "-L"], capture_output=True, text=True, timeout=5,
                                env={**os.environ, "LC_ALL": "C"})
        return result.returncode == 0 and result.stdout.strip() == "No modems were found"
    except (OSError, subprocess.TimeoutExpired):
        return False


OVERRIDE = Path("/run/systemd/system/ModemManager.service.d/90-fleur-ccci.conf")
OVERRIDE_TEXT = ("[Service]\nExecStart=\n"
                 "ExecStart=/usr/bin/python3 -B /usr/local/lib/fleur-lte/fleur_mm.py\n"
                 "Restart=no\n")


def restore_modemmanager():
    if not OVERRIDE.exists():
        return
    if OVERRIDE.read_text() != OVERRIDE_TEXT:
        raise RuntimeError("Чужая настройка ModemManager")
    subprocess.run(["systemctl", "stop", "ModemManager.service"], check=True, timeout=30)
    OVERRIDE.unlink()
    subprocess.run(["systemctl", "daemon-reload"], check=True, timeout=30)
    subprocess.run(["systemctl", "start", "--no-block", "ModemManager.service"], check=True)


def run_bridge():
    # Владение именем D-Bus передаётся через штатную службу. Это исключает
    # повторную активацию обычного ModemManager во время передачи.
    restore_modemmanager()
    if not no_other_modems():
        raise RuntimeError("ModemManager занят или недоступен")
    OVERRIDE.parent.mkdir(parents=True, exist_ok=True)
    with OVERRIDE.open("x") as f:
        f.write(OVERRIDE_TEXT)
    try:
        subprocess.run(["systemctl", "daemon-reload"], check=True, timeout=30)
        subprocess.run(["systemctl", "restart", "ModemManager.service"], check=True, timeout=45)
        while subprocess.run(["systemctl", "is-active", "--quiet", "ModemManager.service"]).returncode == 0:
            time.sleep(3)
        raise RuntimeError("Адаптер CCCI остановлен")
    finally:
        restore_modemmanager()


def main():
    mode = sys.argv[1]
    if mode == "restore":
        restore_modemmanager()
        return 0
    commands = {
        "fs": ["fleur-ccci-fs-service.py", "--root", str(ROOT), "--fleur", "--writable", "--trace"],
        "rpc": ["fleur-ccci-rpc-service.py"],
        "bridge": ["fleur_mm.py"],
    }
    command = commands[mode]
    print("Ожидание готовности", mode, flush=True)
    while not ready(mode):
        time.sleep(2)
    if mode != "bridge":
        os.chdir(BASE)
        os.execv(sys.executable, [sys.executable, "-B", str(BASE / command[0]), *command[1:]])
    run_bridge()
    return 1


if __name__ == "__main__":
    sys.exit(main())
