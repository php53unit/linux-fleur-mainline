"""Сборка из проверенного v367. Изменяются только init и два источника bootargs."""
import gzip
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from boot352 import align, entries, pack, record, unpack
from lk355 import layout, require
from ready352 import PINS


def delay(data):
    # Сохраняем размер и смещения таблицы DTB и заголовка boot v2.
    require(data.count(b" panic=0 ") == 1 and data.count(b"panic=") == 1, "panic")
    return data.replace(b" panic=0 ", b" panic=5 ")


source = Path(sys.argv[1]).read_bytes()
require(sha256(source).hexdigest() == PINS[367], "v367")
kernel, oldram, dt = unpack(source)
require(pack(source, kernel, oldram, dt) == source, "roundtrip")
old, trailer = entries(gzip.decompress(oldram))
fields, init = old["init"]
marker = b"busybox mount -t devtmpfs devtmpfs /dev\n"
require(init.count(marker) == 1, "init mount")
gate = init[init.index(b"if awk "):init.index(b" /proc/cmdline &&") + len(b" /proc/cmdline")]
# Таймер не зависит от открытия ACM и не меняет режимы при неоднозначном слоте.
timer = gate.replace(b"if awk ", b"if /bin/busybox awk ") + b"""; then
    (
        /bin/busybox sleep 90 || exit 1
        /bin/busybox reboot -nf
    ) </dev/null &
    echo "MIEL373 LIMIT=90" >/dev/console
fi
"""
newinit = init.replace(marker, marker + timer)
subprocess.run(["dash", "-n"], input=newinit, check=True)
items = old.copy()
meta = fields.copy()
meta[6] = len(newinit)
items["init"] = meta, newinit
raw = b"".join(record(k, *v) for k, v in items.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), compresslevel=9, mtime=0)
header = delay(source[:2048])
tree = delay(dt)
blob = pack(header, kernel, ram, tree)
layout(blob)
require(unpack(blob) == [kernel, ram, tree], "components")
require(entries(gzip.decompress(ram)) == (items, trailer), "archive")
args = subprocess.check_output(["fdtget", "-", "/chosen", "bootargs"], input=tree[64:])
require(b"panic=5" in args.split(), "chosen")
name = "boot-b-v373-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
print(f"V373_IMAGE_OK bytes={len(blob)} panic=5 limit=90")
