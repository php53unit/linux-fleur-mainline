"""Только локальная сверка цепочки boot из архивной сборки Xiaomi."""
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
import sys

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from lk355 import inspect_lk, require
from ready352 import PINS


def metadata(data):
    # Фиксированный профиль двух AVB0 из архива, не универсальный парсер.
    require(data[:4] == b"AVB0", "AVB0")
    auth, aux, algo = unpack_from(">QQI", data, 12)
    require((auth, algo) == (320, 1) and 256 + auth + aux <= len(data), "AVB header")
    require(unpack_from(">4Q", data, 32) == (0, 32, 32, 256), "authentication")
    require(unpack_from(">I", data, 120)[0] == 0, "flags")
    key_at, key_len = unpack_from(">QQ", data, 64)
    start, size = unpack_from(">QQ", data, 96)
    block = data[256 + auth:256 + auth + aux]
    require(key_at + key_len <= aux and key_len == 520 and start + size <= aux, "aux")
    key = block[key_at:key_at + key_len]
    require(unpack_from(">I", key)[0] == 2048, "RSA size")
    public = rsa.RSAPublicNumbers(65537, int.from_bytes(key[8:264], "big")).public_key()
    signed = data[:256] + block
    require(sha256(signed).digest() == data[256:288], "AVB digest")
    public.verify(data[288:544], signed, padding.PKCS1v15(), hashes.SHA256())
    descriptors = []
    pos = start
    while pos < start + size:
        tag, length = unpack_from(">QQ", block, pos)
        pos += 16
        require(length % 8 == 0 and pos + length <= start + size, "descriptor")
        descriptors.append((tag, block[pos:pos + length]))
        pos += length
    return key, descriptors


def verify_boot(root, boot):
    _, descriptors = metadata(root)
    chain, = [d for tag, d in descriptors if tag == 4 and d[76:80] == b"boot"]
    require(unpack_from(">4I", chain) == (3, 4, 520, 0), "boot chain")
    magic, major, minor, size, at, length = unpack_from(">4sIIQQQ", boot, len(boot) - 64)
    require((magic, major, minor) == (b"AVBf", 1, 0), "footer")
    require(0 < size <= at and at + length <= len(boot) - 64, "footer bounds")
    key, parts = metadata(boot[at:at + length])
    require(key == chain[80:600], "chain key")
    desc, = [d for tag, d in parts if tag == 2]
    require(unpack_from(">Q32s4I", desc) == (size, b"sha256".ljust(32, b"\0"), 4, 32, 32, 0), "boot hash")
    require(desc[116:120] == b"boot", "partition")
    require(sha256(desc[120:152] + boot[:size]).digest() == desc[152:184], "payload")
    return size


lk, root, stock, diag = (Path(p).read_bytes() for p in sys.argv[1:])
inspect_lk(lk)
require(sha256(root).hexdigest() == "b540b8c32b40c83959e45dae339e5923f9782d9a4e236fb30a5c87a613b5ec13", "vbmeta")
require(sha256(stock).hexdigest() == "2efabaa3246b9017c05a7f3b60f4c9bc24a9f92666a2744fa8101606cc0a2c6d", "stock")
require(sha256(diag).hexdigest() == PINS[367], "v367")
# В данной сборке три поля читаются из одного байта описания слота.
for pc, code in ((0x50d40, "14f8140cc0f30210"), (0x50da6, "14f8140cc009"),
                 (0x50e0a, "14f8140c10f00f0018bf012009b030bd")):
    require(lk.startswith(bytes.fromhex(code), pc), hex(pc))
for slot in (b"a", b"b"):
    for key in (b"slot-successful:", b"slot-unbootable:", b"slot-retry-count:"):
        require(key + slot + b"\0" in lk, "LK slot strings")
size = verify_boot(root, stock)
require(diag[-64:-60] != b"AVBf", "unexpected footer")
print(f"V369_AVB_OK signatures=2 stock_payload={size} v367_footer=absent rollback_location=3")
