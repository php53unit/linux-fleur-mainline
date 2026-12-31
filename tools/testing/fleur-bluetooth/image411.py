#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Подготовить образ Bluetooth с выводом загрузки в консоль."""
import gzip
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "fleur-wifi"))
from boot352 import align, entries, pack, record, unpack


def release(data):
    match = re.search(rb"vermagic=([^ \x00]+)", data)
    if not match:
        raise ValueError("нет vermagic")
    return match[1]


base, image, module, output = map(Path, sys.argv[1:])
blob = base.read_bytes()
if sha256(blob).hexdigest() != "eaf735202e41a33da8bf742836a3f289c8adcac589f44a48949d1d3e6d46aeb1":
    raise ValueError("неизвестный базовый образ")
kernel = image.read_bytes()
driver = module.read_bytes()
if kernel[56:60] != b"ARM\x64" or not driver.startswith(b"\x7fELF"):
    raise ValueError("формат ядра или модуля")
if b"bt411_enable" not in driver or b"registered" not in driver:
    raise ValueError("нет транспорта Bluetooth")
_, ram, dt = unpack(blob)
files, trailer = entries(gzip.decompress(ram))
version = release(driver)
if b"Linux version " + version + b" " not in kernel:
    raise ValueError("версия ядра не совпадает с conn405")
for name, (_, data) in files.items():
    if name.endswith(".ko") and name != "conn405.ko" and release(data) != version:
        raise ValueError(f"несовместимый модуль {name}")

# Сохраняем последовательную консоль и добавляем экранную.
header = bytearray(blob[:2048])
cmdline = bytes(header[64:576]).split(b"\0", 1)[0]
if b"console=tty0" in cmdline or b"console=ttyS0,921600n8" not in cmdline:
    raise ValueError("неизвестная конфигурация консоли")
cmdline += b" console=tty0 loglevel=7 systemd.show_status=1"
if len(cmdline) >= 512:
    raise ValueError("слишком длинная командная строка")
header[64:576] = cmdline.ljust(512, b"\0")

boot_init = files["init"][1]
marker = b"busybox --install -s /bin\n"
if boot_init.count(marker) != 1:
    raise ValueError("неизвестный init")
boot_init = boot_init.replace(marker, marker + b'\nmiel_boot_stage() {\n    printf \'<5>MIEL411 boot: %s\\n\' "$1" > /dev/kmsg || :\n}\nmiel_boot_stage init\n')
for before, stage in (
    (b"    if insmod /miel-wmt-memory.ko; then", b"hardware"),
    (b"    if /wait-wifi-resources; then", b"wifi"),
    (b"# Try the verified SD root", b"sd-root"),
    (b"        exec /handoff", b"handoff"),
    (b"/report345 ||", b"ram-fallback"),
):
    if boot_init.count(before) != 1:
        raise ValueError("неизвестный этап init")
    if before.startswith(b"#") or before.startswith(b"/"):
        boot_init = boot_init.replace(before, b"miel_boot_stage " + stage + b"\n" + before)
    else:
        indent = before[:len(before) - len(before.lstrip())]
        boot_init = boot_init.replace(before, indent + b"miel_boot_stage " + stage + b"\n" + before)

init = files["start407"][1]
anchor = b'    insmod "/$mod.ko"\n'
step = b'    echo "$mod" >/run/step407\n'
if init.count(anchor) != 1 or init.count(step) != 1:
    raise ValueError("неизвестный порядок запуска")
init = init.replace(step, b"""    printf '<5>MIEL411 boot: module %s\\n' "$mod" > /dev/kmsg || :
""" + step)
init = init.replace(anchor, b'    if [ "$mod" = conn405 ]; then\n'
                    b'        insmod "/$mod.ko" bt411_enable=1\n'
                    b'    else\n        insmod "/$mod.ko"\n    fi\n')
for script in (init, boot_init):
    subprocess.run(["dash", "-n"], input=script, check=True)
for name, data in (("conn405.ko", driver), ("start407", init), ("init", boot_init)):
    meta = files[name][0].copy()
    meta[6] = len(data)
    files[name] = meta, data
raw = b"".join(record(k, *v) for k, v in files.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), mtime=0, compresslevel=6)
result = pack(bytes(header), gzip.compress(kernel, mtime=0, compresslevel=6), ram, dt)
if unpack(result)[1:] != [ram, dt] or len(result) > 64 << 20:
    raise ValueError("проверка образа")
with output.open("xb") as f:
    f.write(result)
print("MIEL_BT411_IMAGE_OK", len(result), sha256(result).hexdigest())
