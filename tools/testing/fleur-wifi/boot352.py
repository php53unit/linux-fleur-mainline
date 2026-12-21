"""Чтение локальных образов Android boot v2 с архивом newc."""
from hashlib import sha1
import struct


def align(n, size):
    return (n + size - 1) // size * size


def unpack(blob):
    kernel, _, ram, _, second, _, _, page, version = struct.unpack_from("<9I", blob, 8)
    dt = struct.unpack_from("<I", blob, 1648)[0]
    if blob[:8] != b"ANDROID!" or (page, version, second) != (2048, 2, 0):
        raise ValueError("boot header")
    pos = page
    result = []
    for size in (kernel, ram, dt):
        result.append(blob[pos:pos + size])
        pos += align(size, page)
    if pos != len(blob) or len(blob) > 64 << 20:
        raise ValueError("boot size")
    return result


def entries(raw):
    pos = 0
    result = {}
    while True:
        head = raw[pos:pos + 110]
        if head[:6] != b"070701":
            raise ValueError("newc header")
        fields = [int(head[i:i + 8], 16) for i in range(6, 110, 8)]
        end = pos + 110 + fields[11]
        name = raw[pos + 110:end - 1].decode("utf-8")
        start = align(end, 4)
        pos = align(start + fields[6], 4)
        if name == "TRAILER!!!":
            if any(raw[pos:]):
                raise ValueError("unexpected additional archive")
            return result, fields
        if name in result or raw[end - 1] or pos > len(raw):
            raise ValueError("invalid entry")
        result[name] = (fields, raw[start:start + fields[6]])


def record(name, fields, data):
    head = b"070701" + b"".join(f"{v:08X}".encode() for v in fields) + name.encode() + b"\0"
    return head.ljust(align(len(head), 4), b"\0") + data.ljust(align(len(data), 4), b"\0")


def pack(source, kernel, ram, dt):
    header = bytearray(source[:2048])
    struct.pack_into("<I", header, 8, len(kernel))
    struct.pack_into("<I", header, 16, len(ram))
    # Идентификатор boot v2 включает размеры пустых second и recovery_dtbo.
    digest = sha1()
    for part in (kernel, ram, b"", b"", dt):
        digest.update(part)
        digest.update(struct.pack("<I", len(part)))
    header[576:596] = digest.digest()
    return bytes(header) + b"".join(p.ljust(align(len(p), 2048), b"\0") for p in (kernel, ram, dt))
