#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Клиент закрытого набора команд Miel USB A. Никогда не выводит содержимое блоков."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import time


def require(ok, why):
    if not ok:
        raise ValueError(why)


def send(port, cmd):
    port.write(b"MIEL " + cmd.encode("ascii") + b"\n")


def line(port):
    raw = port.readline(512)
    require(raw.endswith(b"\n") and len(raw) < 512, "нет полного ответа USB")
    return raw.strip().decode("ascii", "strict")


def sd_size(port):
    send(port, "SD")
    answer = line(port)
    if answer == "MIEL SD PREPARE":
        answer = line(port)
    match = re.fullmatch("MIEL SD-READY ([0-9]+)", answer)
    require(match and 0 < int(match[1]) <= 511867617280, "SD не готова: " + answer[:90])
    return int(match[1])


def receive(port, dest, used):
    max_bytes = used + used // 256 + (32 << 20)
    total = index = 0
    last = start = time.monotonic()
    with open(dest, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as out, subprocess.Popen(
            ["zstd", "-q", "-3", "-T2", "-c"], stdin=subprocess.PIPE, stdout=out) as pack:
        try:
            send(port, "COPY")
            while True:
                header = line(port)
                if header == f"MIEL END {index}":
                    require(index and used <= total <= max_bytes, "размер потока Partclone")
                    break
                match = re.fullmatch(r"MIEL BLOCK ([0-9]+) ([0-9]+) ([a-f0-9]{64})", header)
                require(match and int(match[1]) == index, f"ошибка кадра {index}")
                size = int(match[2])
                require(0 < size <= 4194304 and total + size <= max_bytes, "размер блока")
                data = port.read(size)
                require(len(data) == size and sha256(data).hexdigest() == match[3],
                        f"повреждён блок {index}")
                if index == 0:
                    require(data.startswith(b"partclone-image"), "заголовок Partclone")
                require(shutil.disk_usage(dest.parent).free > 2 << 30, "мало места")
                pack.stdin.write(data)
                port.write(f"OK {index}\n".encode())
                total += size
                index += 1
                now = time.monotonic()
                if index == 1 or now - last >= 60:
                    print(f"Принято {total >> 20} МиБ, {total / (now-start) / 1048576:.2f} МиБ/с",
                          flush=True)
                    last = now
        finally:
            pack.stdin.close()
        require(pack.wait() == 0, "сбой сжатия")
        out.flush()
        os.fsync(out.fileno())
    print("Передача завершена", total, index, flush=True)


def verify(path, checker):
    with subprocess.Popen(["zstd", "-qdc", "--", path], stdout=subprocess.PIPE) as unpack:
        result = subprocess.run([checker, "-s", "-", "-L", "/dev/null"],
                                stdin=unpack.stdout, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        unpack.stdout.close()
        require(result.returncode == 0 and unpack.wait() == 0, "ошибка проверки Partclone")
    digest = sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(4 << 20), b""):
            digest.update(data)
    return digest.hexdigest()


def backup(port, output, checker):
    used = sd_size(port)
    print("Занято на SD", used, flush=True)
    require(checker.is_file() and os.access(checker, os.X_OK), "нет partclone.chkimg")
    require(not output.exists(), "назначение занято")
    tmp = output.with_suffix(output.suffix + ".partial")
    manifest = output.with_suffix(output.suffix + ".sha256")
    require(not manifest.exists(), "контрольная сумма уже существует")
    receive(port, tmp, used)
    digest = verify(tmp, checker)
    os.link(tmp, output)
    tmp.unlink()
    with manifest.open("x") as m:
        m.write(f"{digest}  {output.name}\n")
        m.flush()
        os.fsync(m.fileno())
    print("Проверка Partclone и SHA-256 пройдена", digest, flush=True)


def main():
    import serial
    import serial.tools.list_ports
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("status", "sd", "backup", "ufs", "log", "reboot"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--checker", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    devices = [d.device for d in serial.tools.list_ports.comports()
               if (d.vid, d.pid, d.product) == (0x1d6b, 0x0104, "Miel USB inventory A")]
    require(len(devices) == 1, "нет единственного Miel USB A")
    with serial.Serial(devices[0], timeout=50, write_timeout=5, exclusive=True) as port:
        port.reset_input_buffer()
        send(port, "STATUS")
        status = line(port)
        require(status in ["MIEL SERVICE A " + m for m in ("idle", "sd", "locked", "ufs")],
                "неизвестный режим USB")
        print(status, flush=True)
        if args.action == "status":
            return
        if args.action == "backup":
            require(args.out and args.checker, "нужны --out и --checker")
            backup(port, args.out, args.checker)
        elif args.action == "sd":
            print("SD", sd_size(port), flush=True)
        elif args.action == "reboot":
            send(port, "REBOOT")
            require(line(port) == "MIEL REBOOTING", "отказ перезагрузки")
        else:
            send(port, args.action.upper())
            seen = False
            for _ in range(60):
                reply = line(port)
                print(reply, flush=True)
                require(not reply.startswith(("MIEL ERROR", "MIEL DENIED")), "отказ устройства")
                if reply.startswith("MIEL-UFS MAP "):
                    seen = True
                if reply == "MIEL LOG END" or (reply == "MIEL UFS COMPLETE" and seen):
                    return
            raise ValueError("нет окончания отчёта")


if __name__ == "__main__":
    main()
