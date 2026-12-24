#!/usr/bin/env python3
"""Прочитать только заголовок первого запроса CCCI FS для диагностики ABI."""
import argparse
import os
import select
import struct
import sys

HEADER = struct.Struct("<4I")
FS_RX = 14
# Размеры старого интерфейса MediaTek. Для MT6781 соответствие не доказано.
LEGACY_BUFFER_COUNT = 5
LEGACY_BUFFER_SIZE = 16388


def legacy_candidate(data):
    """Проверить форму заголовка старого FS, не читая общую память."""
    if len(data) != HEADER.size:
        return False
    address, length, channel, index = HEADER.unpack(data)
    return (address != 0 and channel & 0xffff == FS_RX
            and 4 <= length <= LEGACY_BUFFER_SIZE
            and index < LEGACY_BUFFER_COUNT)




def header_flags(data):
    """Вернуть только признаки заголовка без адреса и содержимого."""
    if len(data) != HEADER.size:
        raise ValueError("неполный заголовок CCCI FS")
    first, size, channel, index = HEADER.unpack(data)
    if channel & 0xffff != FS_RX:
        raise ValueError("неожиданный канал CCCI FS")
    return bool(first & (1 << 30)), bool(first & (1 << 31)), size, index

def parse_header(data):
    if len(data) != HEADER.size:
        raise ValueError("неполный заголовок CCCI FS")
    _, size, channel, reserved = HEADER.unpack(data)
    if channel & 0xffff != FS_RX:
        raise ValueError("неожиданный заголовок CCCI FS")
    return size, reserved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", default="/dev/ccci_fs")
    parser.add_argument("--timeout", type=float, default=45)
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("тайм-аут должен быть положительным")
    try:
        fd = os.open(args.device, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            poll = select.poll()
            poll.register(fd, select.POLLIN)
            if not poll.poll(round(args.timeout * 1000)):
                raise RuntimeError("запрос FS не получен")
            # Не читаем имя файла или содержимое запроса.
            header = os.read(fd, HEADER.size)
            size, reserved = parse_header(header)
            candidate = int(legacy_candidate(header))
            bit30, bit31, _, _ = header_flags(header)
            print(f"FS data1={size:#x} reserved={reserved:#x} legacy_shape={candidate} "
                  f"bit30={int(bit30)} bit31={int(bit31)}", flush=True)
        finally:
            # Закрытие порта очищает оставшуюся очередь. Применять только при диагностике.
            os.close(fd)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"FS: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
