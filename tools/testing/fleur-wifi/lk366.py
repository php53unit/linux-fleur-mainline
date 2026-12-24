"""Сверка происхождения SCP-reserved и сборка теста по материалам v365."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import subprocess
import sys

from boot352 import align, unpack
from lk355 import inspect_lk, require
from ready352 import PIN

lk, diag, stock = (Path(p).read_bytes() for p in sys.argv[1:])
inspect_lk(lk)
require(sha256(diag).hexdigest() == PIN, "v351")
require(sha256(stock).hexdigest() == "2efabaa3246b9017c05a7f3b60f4c9bc24a9f92666a2744fa8101606cc0a2c6d", "stock")
for pc, code in {
    0x1e8dc: "70b5002482b0764601940ef0c9fe002836d01e4a4ff0ff3105467a4421f00cfb011e20db",
    0x1e900: "1a4a284601ab7a4421f082f90546f8b11749019a794420f0c9fb04461548b4fa84f46409784439f0f1ff10b11ff04afd04461148214678441ff08afa204602b070bd",
    0x1e942: "0e4878441ff083fa204602b070bd0b4878441ff07cfa2846f0e70949304679441ff01ffb",
    0x1eb92: "fff7a3fe002800f0ad81e6484ff4801ae6494ff0000b6ff0c0440025784400680026006879444ff4401200230591cde900ab4830cde90245049626f086fa",
    0x1ebe6: "3b68002b00f09481",
    0x1eef6: "304878441ef0a9fff1e7",
    0x1ef16: "2b4878441ef099ffe1e7",
}.items():
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))
for pc, literal, name in (
    (0x1e8fa, 0x1e968, b"mediatek,scp"), (0x1e90a, 0x1e96c, b"status"),
    (0x1e918, 0x1e970, b"okay"), (0x1e928, 0x1e974, b"scp"),
    (0x1ebba, 0x1ef3c, b"SCP-reserved"),
):
    require(lk.startswith(name + b"\0", pc + unpack_from("<I", lk, literal)[0]), "LK string")

# У штатного образа есть хвост AVB, поэтому берём DT по полям заголовка.
k, _, r = unpack_from("<3I", stock, 8)
at = 2048 + align(k, 2048) + align(r, 2048)
dt = unpack(diag)[2][64:]
for tree, status in ((stock[at + 64:at + unpack_from("<I", stock, 1648)[0]], b"okay"),
                     (dt, b"disabled")):
    for key, value in (("compatible", b"mediatek,scp"), ("status", status)):
        actual = subprocess.check_output(["fdtget", "-", "/scp@10500000", key], input=tree)
        require(actual.strip() == value, key)
offset = unpack_from(">I", dt, 16)[0]
guards = dt[offset:offset + 208]
require(sha256(guards).hexdigest() == "a0530aa1ca98668c593acd8ef495ff5281b64643cba6b06c6d7a54466b6e1581", "memreserve")
require((0x9fc00000, 0x400000) in [unpack_from(">QQ", guards, i) for i in range(0, 192, 16)], "SCP guard")

# Повторяем исходные проверки v365. Меняем только проверку количества в копии.
lab = Path(__file__).parent
script = Path("test365").read_text(encoding="utf-8")
before, marker, _ = script.partition("echo V365_OK")
require(marker and before.count('test "$#" -eq 24') == 1, "v365 fixture")
body = before.split("cat >verify <<'END'\n")[1].split("\nEND\n")[0]
candidate = body.replace('test "$#" -eq 24', (lab / "scp366.sh").read_text(encoding="utf-8"))
Path("test366").write_text(before + "cat >candidate <<'END'\n" + candidate +
                           "\nEND\n" + (lab / "cases366.sh").read_text(encoding="utf-8"), encoding="utf-8")
print("V366_LK stock=okay v351=disabled override=possible guard=4MiB")
