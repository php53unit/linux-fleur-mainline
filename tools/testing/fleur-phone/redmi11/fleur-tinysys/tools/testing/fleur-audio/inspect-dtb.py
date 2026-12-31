#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверить аудиоузлы DTB Miel без изменения дерева."""
import argparse
from pathlib import Path
import struct

AFE = "/mt6781-afe-pcm@11210000"
TOP = "/topckgen@10000000"
INFRA = "/infracfg_ao@10001000"
AUDIO = "/audio@11210000"


def tree(data):
    # Читаем только структуру FDT и проверяем границы перед каждым чтением.
    if len(data) < 40:
        raise ValueError("короткий FDT")
    h = struct.unpack_from(">10I", data)
    magic, total, off, strings, _, version, _, _, size_s, size = h
    if magic != 0xd00dfeed or version < 17 or total > len(data):
        raise ValueError("неверный FDT")
    if off + size > total or strings + size_s > total:
        raise ValueError("границы FDT")
    block = data[off:off + size]
    names = data[strings:strings + size_s]
    pos, stack, nodes = 0, [], {}
    while pos + 4 <= len(block):
        token = struct.unpack_from(">I", block, pos)[0]
        pos += 4
        if token == 1:
            end = block.index(0, pos)
            stack.append(block[pos:end].decode())
            path = "/" + "/".join(stack[1:])
            nodes[path] = {}
            pos = (end + 4) & ~3
        elif token == 2:
            if not stack:
                raise ValueError("лишний END_NODE")
            stack.pop()
        elif token == 3:
            length, nameoff = struct.unpack_from(">II", block, pos)
            pos += 8
            if not stack or pos + length > len(block):
                raise ValueError("неверное свойство")
            name = names[nameoff:names.index(0, nameoff)].decode()
            nodes["/" + "/".join(stack[1:])][name] = block[pos:pos + length]
            pos = (pos + length + 3) & ~3
        elif token == 4:
            continue
        elif token == 9:
            if stack:
                raise ValueError("незакрытый узел")
            return nodes
        else:
            raise ValueError("неизвестный токен FDT")
    raise ValueError("нет конца FDT")


def inspect(source):
    nodes = tree(source.read_bytes())
    expected = {AFE: b"mediatek,mt6781-sound", TOP: b"syscon",
                INFRA: b"syscon", AUDIO: b"syscon"}
    for path, compatible in expected.items():
        if path not in nodes or compatible not in nodes[path].get("compatible", b"").split(b"\0"):
            raise ValueError("неожиданный узел: " + path)
    pins = nodes[AFE].get("pinctrl-names", b"").split(b"\0")
    for pin in (b"aud_dat_mosi_on", b"aud_dat_mosi_off",
                b"aud_dat_miso0_on", b"aud_dat_miso0_off",
                b"aud_dat_miso1_on", b"aud_dat_miso1_off"):
        if pin not in pins:
            raise ValueError("нет состояния контакта: " + pin.decode())
    def status(path):
        if path not in nodes:
            return "missing"
        return nodes[path].get("status", b"okay\0").rstrip(b"\0").decode()

    return {
        "afe": nodes[AFE].get("status", b"okay\0").rstrip(b"\0").decode(),
        "pwrap": status("/pwrap@1000d000"),
        "codec": status("/mt6366_snd"),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    args = p.parse_args()
    for name, value in inspect(args.source).items():
        print(f"{name}={value}")
    print("Проверка не подтверждает доступ к PMIC и работоспособность звука.")
