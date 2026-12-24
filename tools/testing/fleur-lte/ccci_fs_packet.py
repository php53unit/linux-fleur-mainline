"""Кодек полезной нагрузки CCCI FS. Не обращается к устройству."""
import struct

WORD = struct.Struct("<I")
# Расширенный буфер версии 6 без 16 байт CCCI.
MAX_SIZE = 0x40cc
MAX_ARGS = 6
RESPONSE_MASK = 0xffff0000


def aligned(size):
    return (size + 3) & ~3


def decode(data):
    """Разобрать op, число аргументов и выровненные аргументы."""
    if not 8 <= len(data) <= MAX_SIZE:
        raise ValueError("неверный размер пакета FS")
    operation, count = struct.unpack_from("<II", data)
    if count > MAX_ARGS:
        raise ValueError("слишком много аргументов FS")
    offset = 8
    args = []
    for _ in range(count):
        if offset + WORD.size > len(data):
            raise ValueError("нет длины аргумента FS")
        size, = WORD.unpack_from(data, offset)
        offset += WORD.size
        end = offset + aligned(size)
        if end > len(data):
            raise ValueError("аргумент FS выходит за границы пакета")
        args.append(bytes(data[offset:offset + size]))
        offset = end
    if offset != len(data):
        raise ValueError("лишние байты в пакете FS")
    return operation, tuple(args)


def encode(operation, args, *, response=False):
    """Собрать пакет с нулевым заполнением до границы слова."""
    if not 0 <= operation <= 0xffffffff:
        raise ValueError("неверный код FS")
    args = tuple(args)
    if len(args) > MAX_ARGS:
        raise ValueError("слишком много аргументов FS")
    if response:
        operation |= RESPONSE_MASK
    size = 8 + sum(WORD.size + aligned(len(arg)) for arg in args)
    if size > MAX_SIZE:
        raise ValueError("ответ FS превышает размер буфера")
    result = bytearray(struct.pack("<II", operation, len(args)))
    for arg in args:
        result.extend(WORD.pack(len(arg)))
        result.extend(arg)
        result.extend(bytes(aligned(len(arg)) - len(arg)))
    return bytes(result)
