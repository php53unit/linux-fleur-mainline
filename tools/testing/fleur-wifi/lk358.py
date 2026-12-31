"""Сопоставление полей приёма, диспетчера и записи boot в локальном LK."""
from pathlib import Path
from struct import unpack_from
import sys

from lk355 import inspect_lk, layout, require
from ready352 import PIN
from hashlib import sha256

lk, image = (Path(arg).read_bytes() for arg in sys.argv[1:])
inspect_lk(lk)
require(sha256(image).hexdigest() == PIN, "v351")
dt = layout(image)


def word(offset):
    return unpack_from("<I", lk, offset)[0]


def check(pc, code):
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))


# Инициализация. Ветка при значении 99 минует вызов 0x28e5c.
check(0x296ce, "632b07d0")
check(0x296de, "fff7bdfb")
check(0x296f8, "daf7f8fc214601f0abf8")
check(0x40ec, "4ff09c407047")
check(0x2a858, "2de9f04f0646")
check(0x2a890, "4ff00065")
check(0x2a8a4, "dff884292b46dff884e90b21dff88009ba5878441446dff87c29266057f80e407a442560")
base, capacity = 0x4e000000, 128 << 20
got = 0x2a87e + word(0x2b21c)
buffer = word(got + word(0x2b22c))
limit = word(got + word(0x2b230))

# Один из путей download. Фиксируем только проверенную ветку.
check(0x2adbc, "dff810160122dff81006002379587844fef734ff")
require(lk.startswith(b"download:\0", 0x2adce + word(0x2b3d4)), "download")
require(word(got + word(0x2b3d0)) == word(0x274) + 0x3b011 - 512, "handler")
check(0x3b02a, "2046fef7ecfa08b1")
check(0x3960e, "dff8d48190f80090f844")
check(0x396a6, "504a504b58f802703d6058f803301b68a34253d3")
check(0x396f8, "404a3146404b58f80220106058f803301868f0f725fb831b18bf012353ead07339d13a4831463e60")
require(0x3961a + word(0x397e4) == got, "GOT")
received = word(got + word(0x397e8))
require(word(got + word(0x397ec)) == limit and word(got + word(0x39800)) == buffer, "receive")

# Диспетчер передаёт адрес и длину как r1 и r2. В начале cmd_boot
# копия заголовка не равнозначна привязке всей записи boot.
check(0x2a280, "dff87c81dff87cb17d442d685e4e5f4cf844d8f800805e4bfb44dbf800b0")
check(0x2a386, "2c48ba687b697844d8f800101044dbf800209847")
check(0x2c65e, "0f469146")
check(0x2c66c, "394640f27c620446c94d12f04aeb3846002623f09bf9")
require(word(0x2a294 + word(0x2a400)) == buffer, "r1")
require(word(0x2a29c + word(0x2a404)) == received, "r2")
table = 0x5069c + word(0x506d4)
record = word(0x274) + table - 512 + 12
require(len({record, buffer, limit, received}) == 4 and word(table + 12) == 0, "boot field")
require(dt < len(image) <= capacity, "capacity")
Path("layout358").write_text(f"{base} {capacity} {len(image)} {dt}\n", encoding="ascii")
print(f"V358_LK base={base:#x} capacity={capacity} image={len(image)} binding=unproven")
