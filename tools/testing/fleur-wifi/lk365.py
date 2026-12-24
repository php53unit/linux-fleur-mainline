"""Сверка LK и подготовка изолированных проверок init из v351."""
import gzip
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack_from
import subprocess
import sys

from boot352 import entries, unpack
from lk355 import inspect_lk, require
from ready352 import PIN

lk, image, archive = (Path(p).read_bytes() for p in sys.argv[1:])
inspect_lk(lk)
require(sha256(image).hexdigest() == PIN, "v351")
require(sha256(archive).hexdigest() == "9d5ca36e3c55afb9f659d000dde03ad0421fead845c8efd7635cc97ddd5da01c", "memory.txt")
for pc, code in {
    0x26e36: "8aa880211df07ffa002840f00981",
    0x26ede: "dff8281a4846794418f069ff051ec0f2c280fcf73cfd002840f08b81dff8102a10230093294648468aab7a4419f0dbfa",
    0x44350: "03f54661d3f8588c9a6c8146d1e90067d3e91401",
    0x443c0: "5ee902230cf1010cdee900010ef1980ebb4208bfb2423cbf1f46164612184b419d4208bf94423cbf14461d46c445e7d1",
    0x443f0: "dde90223bb4208bfb2423cbf16461f46ab45c7f3072008bfa2454fea004028bf5446069728bf5d46a41b65eb0705",
    0x4446a: "c9f80800c4f3074a1f484eea032341ea0a21089589e80c003b463246c9f80c10",
}.items():
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))
for pc, off, name in ((0x26ee8, 0x27908, b"/memory"), (0x26f0c, 0x2790c, b"reg")):
    require(lk.startswith(name + b"\0", pc + unpack_from("<I", lk, off)[0]), "literal")

_, ram, dt = unpack(image)
files = entries(gzip.decompress(ram))[0]
init = files["init"][1].decode()
check = files["check-memory"][1].decode()
data = dict(line.split() for line in archive.decode().splitlines())
blocks = {k.split("/")[1]: v for k, v in data.items() if k.startswith("reserved-memory/mblock-")}
layout = files["memory-layout"][1].decode()
kinds = {line.split()[0]: line.split()[2] for line in layout.splitlines()}
extras = {n.split("-", 2)[2] for n in blocks} - kinds.keys()
require(extras == {"dramc-rk0", "dramc-rk1", "SCP-reserved"}, "extra blocks")
require(data["memory/reg"] == pack(">QQ", 1 << 30, 8 << 30).hex(), "window")

# Выполняем только фрагменты сравнения в гостевой RAM, без загрузки модулей.
gate = init[init.index("if awk "):init.index("/check-memory &&")].replace("/proc/", "./")
reserved = check[check.index("cd reserved-memory"):check.index("p=zone-movable-cma-memory")]
reserved = reserved.replace("</memory-layout", "<../memory-layout")
# Отмечаем достижение проверки количества после всех 22 сравнений.
count_check = 'test "$#" -eq 24'
require(reserved.count(count_check) == 1, "count guard")
reserved = reserved.replace(count_check, 'echo "$#" >../seen\n' + count_check)
script = """#!/bin/sh
set -eu
export PATH=/bin:/sbin
busybox mount -t proc proc /proc
busybox mount -t sysfs sysfs /sys
busybox --install -s /bin
trap 'echo V365_ABORT; busybox poweroff -f' EXIT
grep -q linux,dummy-virt /proc/device-tree/compatible
mkdir -p /run/v365
cd /run/v365
mkdir -p device-tree/chosen device-tree/memory reserved-memory
gate() {
""" + gate + """true; then echo pass; else echo stop; fi
}
cat >memory-layout <<'END'
""" + layout.rstrip() + "\nEND\n"


def write(path, raw):
    octets = "".join("\\%03o" % x for x in raw)
    return f"printf '{octets}' >{path}\n"


for key in ("xiaomi,miel-v9-root", "xiaomi,miel-v16", "memory/reg"):
    node, prop = ("/memory", "reg") if key == "memory/reg" else ("/chosen", key)
    raw = subprocess.check_output(["fdtget", "-tbx", "-", node, prop], input=dt[64:])
    script += write("device-tree" + node + "/" + prop, bytes(int(x, 16) for x in raw.split()))
script += "echo androidboot.slot_suffix=_b >cmdline\ntest \"$(gate)\" = stop\n"
for value, expect in ((data["memory/reg"], "pass"), (pack(">QQ", 1 << 30, 6 << 30).hex(), "stop"),
                      (pack(">QQQQ", 1 << 30, 4 << 30, 5 << 30, 4 << 30).hex(), "stop"),
                      (data["memory/reg"], "pass")):
    script += write("device-tree/memory/reg", bytes.fromhex(value))
    script += f'test "$(gate)" = {expect}\n'
script += 'echo androidboot.slot_suffix=_a >>cmdline\ntest "$(gate)" = stop\n'
# Снимок содержит reg, поэтому наличие no-map моделируем по требованиям v351.
for name, value in blocks.items():
    path = "reserved-memory/" + name
    script += "mkdir " + path + "\n" + write(path + "/reg", bytes.fromhex(value))
    if kinds.get(name.split("-", 2)[2], "nomap") == "nomap":
        script += "touch " + path + "/no-map\n"
script += "cat >verify <<'END'\nset -eu\n" + check[check.index("hex()"):check.index("test \"$(hex chosen")] + reserved + """END
if sh verify; then exit 1; fi
test "$(cat seen)" = 25
# Создаём второй синтетический набор отдельно от архива.
mv reserved-memory/mblock-*-SCP-reserved ./extra
sh verify
test "$(cat seen)" = 24
echo V365_OK static=stop archive_reg=pass split=stop blocks25=stop synthetic24=pass
trap - EXIT
busybox poweroff -f
"""
Path("test365").write_text(script, encoding="utf-8")
print("V365_LK memory=16 archive_blocks=25")
