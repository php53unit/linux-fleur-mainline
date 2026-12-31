"""3GPP TS 23.040, 23.038. Только входящие текстовые SMS-DELIVER."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import re


GSM = ("@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ"
       " !\"#¤%&'()*+,-./0123456789:;<=>?¡ABCDEFGHIJKLMNOPQRSTUVWXYZÄÖÑÜ§"
       "¿abcdefghijklmnopqrstuvwxyzäöñüà")
EXT = {10: "\f", 20: "^", 40: "{", 41: "}", 47: "\\", 60: "[", 61: "~",
       62: "]", 64: "|", 101: "€"}


@dataclass(frozen=True, repr=False)
class Part:
    sender: str
    stamp: int
    text: str
    ref: str
    total: int
    seq: int


def valid(condition):
    if not condition:
        raise ValueError("invalid SMS")


def unpack(data, count, offset=0):
    valid(count >= 0 and offset + count * 7 <= len(data) * 8)
    bits = int.from_bytes(data, "little") >> offset
    result = []
    escape = False
    for _ in range(count):
        code = bits & 127
        bits >>= 7
        if escape:
            result.append(EXT.get(code, "�"))
            escape = False
        elif code == 27:
            escape = True
        else:
            result.append(GSM[code])
    return "".join(result) + ("�" if escape else "")


def timestamp(data):
    def bcd(b):
        valid(b & 15 <= 9 and b >> 4 <= 9)
        return (b & 15) * 10 + (b >> 4)

    years, month, day, hour, minute, second = map(bcd, data[:6])
    quarters = bcd(data[6] & 0xf7) * (-1 if data[6] & 8 else 1)
    zone = timezone(timedelta(minutes=15 * quarters))
    return int(datetime(2000 + years, month, day, hour, minute, second, tzinfo=zone).timestamp())


def header(data):
    valid(data and data[0] + 1 <= len(data))
    stop = data[0] + 1
    cursor = 1
    ref, total, seq = "", 1, 1
    while cursor < stop:
        valid(cursor + 2 <= stop)
        kind, length = data[cursor:cursor + 2]
        cursor += 2
        valid(cursor + length <= stop)
        # Для двоичных портов и национальных таблиц нужен отдельный декодер.
        valid(kind not in (4, 5, 0x24, 0x25))
        if kind in (0, 8):
            valid(not ref and length == (3 if kind == 0 else 4))
            part = data[cursor:cursor + length]
            ref = part[:-2].hex()
            total, seq = part[-2:]
            valid(1 <= seq <= total)
        cursor += length
    return stop, ref, total, seq


def decode(pdu, length):
    valid(re.fullmatch(r"[0-9a-fA-F]{2,512}", pdu))
    raw = bytes.fromhex(pdu)
    pos = raw[0] + 1
    valid(raw[0] <= 12 and len(raw) - pos == length)

    def take(size):
        nonlocal pos
        valid(0 <= size <= len(raw) - pos)
        pos += size
        return raw[pos-size:pos]

    flags, count, toa = take(3)
    valid(flags & 3 == 0 and 0 < count <= 20)
    address = take((count + 1) // 2)
    if toa & 0x70 == 0x50:
        sender = unpack(address, count * 4 // 7)
    else:
        digits = "".join(f"{b & 15:x}{b >> 4:x}" for b in address)
        valid(digits[:count].isdigit() and digits[count:] in ("", "f"))
        sender = ("+" if toa & 0x70 == 0x10 else "") + digits[:count]
    sender = "".join(c for c in sender if c.isprintable()).strip()
    valid(sender)
    pid, dcs = take(2)
    valid(pid != 0x40)
    if dcs & 0xc0 == 0 and not dcs & 0x20:
        alphabet = (dcs >> 2) & 3
    elif dcs & 0xf0 == 0xf0 and not dcs & 4:
        alphabet = 0
    else:
        raise ValueError("unsupported SMS")
    valid(alphabet in (0, 2))
    stamp = timestamp(take(7))
    size = take(1)[0]
    data = raw[pos:]
    valid(len(data) <= 140 and len(data) == (size if alphabet else (size * 7 + 7) // 8))
    skip, ref, total, seq = header(data) if flags & 64 else (0, "", 1, 1)
    if alphabet:
        text = data[skip:].decode("utf-16-be")
    else:
        # Заголовок измеряется в октетах, начало текста выровнено по септету.
        padding = (8 * skip + 6) // 7
        text = unpack(data, size - padding, padding * 7)
    return Part(sender, stamp, text.replace("\0", "�"), f"{alphabet}:{ref}", total, seq)
