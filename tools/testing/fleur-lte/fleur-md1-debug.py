#!/usr/bin/python3
"""Однократное наблюдение за CCCI и кольцами планировщика MD1."""
import array
import collections
import fcntl
import mmap
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

MARKER = Path("/var/lib/fleur-md1-debug.once")
BOOT = Path("/sys/kernel/ccci/boot")
EVENTS = Path("/sys/kernel/ccci/md_chn")
TAGS = {0x505441: "ATP", 0x344c: "L4", 0x53494343: "CCIS"}


def snapshot():
    fd = os.open("/dev/ccci_raw_dhl", os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        values = []
        for number in (48, 49):
            value = array.array("I", [0])
            fcntl.ioctl(fd, 0x80044300 + number, value, True)
            values.append(value[0])
        if values != [0x8c200000, 0x1400000]:
            raise ValueError("unexpected RAW DHL layout")
        with mmap.mmap(fd, values[1], flags=mmap.MAP_SHARED, prot=mmap.PROT_READ) as memory:
            result = []
            for core in range(2):
                offset = 0xe08580 + core * 0x200000
                block = memory[offset:offset + 0x200000]
                rows = list(struct.iter_unpack("<6I", block[:0x1ffff8]))
                if not all((r[2] & 255) == core and r[2] <= 0x301 for r in rows):
                    raise ValueError("unexpected scheduler layout")
                result.append(rows)
            return result
    finally:
        os.close(fd)


def newest(rows):
    gaps = [((b[1] - a[1]) & 0xffffffff) for a, b in zip(rows, rows[1:] + rows[:1])]
    return gaps.index(max(gaps))


def sample():
    rows = snapshot()
    for core, ring in enumerate(rows):
        index = newest(ring)
        print(core, index, ring[index][1], flush=True)
        # Передаём родителю только позиции и время, сами записи остаются в процессе.
    time.sleep(1)
    second = snapshot()
    for core, (old, new) in enumerate(zip(rows, second)):
        start, end = newest(old), newest(new)
        count = (end - start) % len(old)
        if count >= len(old) // 2 or new[start] != old[start]:
            print("invalid", core, flush=True)
            continue
        counts = collections.Counter(TAGS.get(new[(start + i) % len(new)][0])
                                     for i in range(1, count + 1))
        print("counts", core, *(f"{tag}={counts[tag]}" for tag in TAGS.values()), flush=True)


def main():
    if len(sys.argv) == 2 and sys.argv[1] == "--sample":
        sample()
        return
    if not MARKER.is_file():
        return
    MARKER.unlink()
    print("Начата однократная диагностика CCCI", flush=True)
    deadline = time.monotonic() + 300
    last = None
    while time.monotonic() < deadline:
        try:
            state = BOOT.read_text().split()[0]
        except (OSError, IndexError):
            state = "unavailable"
        if state != last:
            print("MD1", state, flush=True)
            last = state
        if state == "md1:4":
            break
        time.sleep(1)
    else:
        print("MD1 не достиг READY за 300 с", flush=True)
        return
    for _ in range(30):
        try:
            proc = subprocess.run([sys.executable, "-I", "-B", __file__, "--sample"],
                                  capture_output=True, text=True, timeout=12)
            if proc.returncode:
                print("Чтение RAW DHL завершилось с кодом", proc.returncode, flush=True)
                break
            for line in proc.stdout.splitlines():
                if line.startswith(("counts ", "invalid ")):
                    print(line, flush=True)
        except (OSError, subprocess.TimeoutExpired):
            print("Чтение RAW DHL недоступно", flush=True)
            break
        time.sleep(1)
    print("Диагностика завершена", flush=True)


if __name__ == "__main__":
    main()
