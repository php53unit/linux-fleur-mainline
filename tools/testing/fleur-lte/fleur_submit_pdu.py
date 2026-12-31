"""Кодирование исходящих SMS-SUBMIT по 3GPP TS 23.040 и 23.038."""
import re
import secrets
from fleur_pdu import GSM, EXT

BASIC = {c: [i] for i, c in enumerate(GSM) if i != 27}
BASIC.update({c: [27, i] for i, c in EXT.items()})


def address(number):
    if not isinstance(number, str) or not re.fullmatch(r"\+?[0-9]{3,15}", number):
        raise ValueError("invalid number")
    digits = number.lstrip("+")
    padded = digits + ("F" if len(digits) % 2 else "")
    packed = bytes(int(padded[i+1] + padded[i], 16) for i in range(0, len(padded), 2))
    return bytes([len(digits), 0x91 if number.startswith("+") else 0x81]) + packed


def pack(septets, header):
    offset = ((len(header)*8 + 6)//7)*7
    value = int.from_bytes(header, "little")
    for i, septet in enumerate(septets):
        value |= septet << (offset + 7*i)
    return value.to_bytes((offset + 7*len(septets) + 7)//8, "little")


def encode(number, body, reference=None):
    dest = address(number)
    if not isinstance(body, str) or not body.strip() or len(body) > 1000 or "\x00" in body:
        raise ValueError("invalid text")
    try:
        chars = [BASIC[c] for c in body]
        gsm = True
    except KeyError:
        chars = [c.encode("utf-16-be") for c in body]
        gsm = False
    sizes = [len(c) if gsm else len(c)//2 for c in chars]
    single, multi = (160, 153) if gsm else (70, 67)
    limit = single if sum(sizes) <= single else multi
    chunks, chunk, count = [], [], 0
    for c, size in zip(chars, sizes):
        if count + size > limit:
            chunks.append(chunk)
            chunk, count = [], 0
        chunk.append(c)
        count += size
    chunks.append(chunk)
    if len(chunks) > 10:
        raise ValueError("too many parts")
    ref = secrets.randbelow(256) if reference is None else reference
    if not 0 <= ref <= 255:
        raise ValueError("invalid reference")
    result = []
    for i, chunk in enumerate(chunks, 1):
        udh = bytes([5, 0, 3, ref, len(chunks), i]) if len(chunks) > 1 else b""
        if gsm:
            symbols = [n for c in chunk for n in c]
            ud = pack(symbols, udh)
            length = len(symbols) + (len(udh)*8 + 6)//7
        else:
            ud = udh + b"".join(chunk)
            length = len(ud)
        # SMSC по умолчанию, SMS-SUBMIT без срока действия и отчёта доставки.
        pdu = b"\x00" + bytes([0x41 if udh else 0x01, 0]) + dest + bytes([0, 0 if gsm else 8, length]) + ud
        result.append((len(pdu)-1, pdu.hex().upper()))
    return result
