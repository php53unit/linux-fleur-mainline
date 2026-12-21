"""Производный образ v351 с двумя строго проверяемыми картами mblock."""
import gzip
from hashlib import sha1, sha256
from pathlib import Path
import struct
import subprocess
import sys

from boot352 import align, entries, unpack
from lk355 import inspect_lk, layout, require
from ready352 import PIN

lab = Path(__file__).parent
lk, source = (Path(p).read_bytes() for p in sys.argv[1:])
inspect_lk(lk)
require(sha256(source).hexdigest() == PIN, "v351")
# Нулевой аргумент SCP, перенос поля в запись и ветка добавления no-map.
for pc, code in {
    0x1ebb2: "0026006879444ff4401200230591cde900ab4830cde90245049626f086fa",
    0x450dc: "2de9f04f93b01090",
    0x4534a: "0b0108ea0a0803eb810309ea0b095b1adb00c21802f61845",
    0x45380: "20990344219803f62c45c2f8281c",
    0x282ac: "1cf07ef9",
    0x4467e: "0aeb060cc4eb0c0c08ebcc0cdcf8703c002b00f0a580022b00f0b480",
    0x447de: "4a4a5846009302997a44cdf824c0fbf76afe002848d1",
}.items():
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))
require(lk.startswith(b"no-map\0", 0x447ea + struct.unpack_from("<I", lk, 0x44908)[0]), "no-map")


def record(name, fields, data):
    head = b"070701" + b"".join(f"{v:08X}".encode() for v in fields) + name.encode() + b"\0"
    return head.ljust(align(len(head), 4), b"\0") + data.ljust(align(len(data), 4), b"\0")


def pack(ram):
    header = bytearray(source[:2048])
    struct.pack_into("<I", header, 16, len(ram))
    # Идентификатор boot v2 включает размеры пустых second и recovery_dtbo.
    digest = sha1()
    for part in (kernel, ram, b"", b"", dt):
        digest.update(part)
        digest.update(struct.pack("<I", len(part)))
    header[576:596] = digest.digest()
    return bytes(header) + b"".join(p.ljust(align(len(p), 2048), b"\0") for p in (kernel, ram, dt))


kernel, oldram, dt = unpack(source)
require(pack(oldram) == source, "v351 roundtrip")
old, trailer = entries(gzip.decompress(oldram))
fields, original = old["check-memory"]
guard = b'test "$#" -eq 24'
require(original.count(guard) == 1, "count")
# В гостевой модели layout находится рядом с каталогом резервов, в initramfs в корне.
rule = (lab / "scp366.sh").read_bytes().split(b"\n", 1)[1].replace(b"../memory-layout", b"/memory-layout")
check = original.replace(guard, rule.rstrip())
subprocess.run(["dash", "-n"], input=check, check=True)
items = old.copy()
meta = fields.copy()
meta[6] = len(check)
items["check-memory"] = (meta, check)
raw = b"".join(record(k, *v) for k, v in items.items()) + record("TRAILER!!!", trailer, b"")
ram = gzip.compress(raw.ljust(align(len(raw), 512), b"\0"), compresslevel=9, mtime=0)
blob = pack(ram)
layout(blob)
require(unpack(blob) == [kernel, ram, dt], "components")
actual, tail = entries(gzip.decompress(unpack(blob)[1]))
require(actual == items and tail == trailer and actual["check-memory"] != old["check-memory"], "newc")
name = "boot-b-v367-wifi.img"
Path(name).write_bytes(blob)
Path("SHA256SUMS").write_text(f"{sha256(blob).hexdigest()}  {name}\n", encoding="ascii")
Path("Image344").write_bytes(gzip.decompress(kernel))
Path("ram344.gz").write_bytes(ram)

# Тестируем именно фрагмент из нового архива с настоящим /memory-layout.
text = actual["check-memory"][1].decode()
body = text[text.index("hex()"):text.index('test "$(hex chosen')]
body += text[text.index("cd reserved-memory"):text.index("p=zone-movable-cma-memory")]
fixture = Path("../test366").read_text(encoding="utf-8")
prefix = fixture.split("cat >candidate <<'END'")[0]
require(prefix != fixture and 'test "$(cat seen)" = 24' in prefix, "fixture")
cases = (lab / "cases366.sh").read_text(encoding="utf-8").replace("V366_OK", "V367_OK")
Path("test367").write_text(prefix + "cat >candidate <<'END'\nset -eu\n" + body + "END\n" + cases, encoding="utf-8")
print("V367_IMAGE_OK changed=check-memory no_map=required usb=351")
