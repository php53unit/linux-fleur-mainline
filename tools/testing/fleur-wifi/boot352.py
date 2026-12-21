"""Чтение локальных образов Android boot v2 с архивом newc."""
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
