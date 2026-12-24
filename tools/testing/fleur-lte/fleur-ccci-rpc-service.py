#!/usr/bin/env python3
"""Ответы MD1 на запросы свойств платы через пользовательский порт CCCI v6."""
import argparse
import os
from pathlib import Path
import re
import struct
import sys

import ccci_fs_packet as packet

HEADER = struct.Struct("<4I")
RX, TX = 32, 33
QUERY_PROPERTY = 0x400f
DEVICE = b"ro.product.device"
VENDOR_DEVICE = b"ro.product.vendor.device"
LEVEL = b"ro.boot.hwlevel"
NAMES = {DEVICE: "device", VENDOR_DEVICE: "vendor_device", LEVEL: "hwlevel"}


def board_properties(compatible, cmdline, bootargs):
    # Используем только фактические значения LK, согласованные с DT.
    boards = compatible.rstrip(b"\0").split(b"\0")
    if boards[0] != b"xiaomi,miel" or b"mediatek,mt6781" not in boards:
        raise ValueError("другая плата")

    def checked(field):
        prefix = b"androidboot." + field + b"="
        values = []
        for source in (cmdline, bootargs.rstrip(b"\0")):
            found = [item[len(prefix):] for item in source.split() if item.startswith(prefix)]
            if len(found) != 1 or not found[0]:
                raise ValueError("неоднозначный параметр LK")
            values.append(found[0])
        if values[0] != values[1]:
            raise ValueError("параметры LK и ядра расходятся")
        return values[0]

    product = checked(b"hwname")
    vendor = checked(b"product.vendor.sku")
    level = checked(b"hwlevel")
    if product != b"miel" or product != checked(b"product.hardware.sku") or vendor != product:
        raise ValueError("не совпадает вариант платы")
    if not re.fullmatch(rb"[A-Za-z0-9._-]{1,15}", level):
        raise ValueError("неверный hwlevel")
    return {DEVICE: product, VENDOR_DEVICE: vendor, LEVEL: level}


def live_properties():
    dt = Path("/sys/firmware/devicetree/base")
    return board_properties((dt / "compatible").read_bytes(), Path("/proc/cmdline").read_bytes(),
                            (dt / "chosen/bootargs").read_bytes())


def reply(frame, props):
    if not 28 <= len(frame) <= 2048:
        raise ValueError("размер RPC")
    tag, size, channel, index = HEADER.unpack_from(frame)
    if size != len(frame) or channel & 0xffff != RX or index >= 2 or tag & (1 << 31):
        raise ValueError("заголовок RPC")
    # Этот RPC передаёт аргументы с тем же выравниванием, что и CCCI FS.
    op, args = packet.decode(frame[HEADER.size:])
    if op != QUERY_PROPERTY or len(args) != 1:
        raise ValueError("неподдерживаемая операция RPC")
    key = args[0].removesuffix(b"\0")
    if not re.fullmatch(rb"[A-Za-z0-9._-]{1,91}", key):
        raise ValueError("неверное имя свойства")
    # Отсутствующее свойство возвращает нулевую длину. Никаких запросов
    # к окружению процесса или файловой системе по имени из пакета MD.
    value = props[key] if key in NAMES else b""
    if len(value) >= 32 or b"\0" in value:
        raise ValueError("значение не помещается в буфер P89")
    payload = packet.encode(op, (packet.WORD.pack(len(value)), value + b"\0"), response=True)
    header = HEADER.pack(tag, HEADER.size + len(payload), (channel & 0xffff0000) | TX, index)
    return header + payload, NAMES.get(key, "absent")


def serve_fd(fd, props):
    print("rpc ready", flush=True)
    while True:
        request = os.read(fd, 4096)
        if not request:
            raise RuntimeError("порт RPC закрыт")
        response, kind = reply(request, props)
        if os.write(fd, response) != len(response):
            raise RuntimeError("неполная запись RPC")
        seq = (HEADER.unpack_from(request)[2] >> 16) & 0x7fff
        print(f"rpc op=400f seq={seq} property={kind} tx={len(response)}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="проверить только DT и параметры LK")
    args = parser.parse_args()
    try:
        props = live_properties()
        if args.check:
            print("rpc board verified")
            return 0
        if Path("/sys/kernel/ccci/version").read_text().strip() != "6":
            raise ValueError("ожидался CCCI v6")
        fd = os.open("/dev/ccci_rpc", os.O_RDWR | os.O_CLOEXEC)
        try:
            serve_fd(fd, props)
        finally:
            os.close(fd)
    except (OSError, ValueError, RuntimeError) as exc:
        print("CCCI RPC", type(exc).__name__, getattr(exc, "errno", None), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
