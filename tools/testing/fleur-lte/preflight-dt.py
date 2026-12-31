#!/usr/bin/env python3
"""Проверка метаданных MD1 в живом DT без обращения к MMIO."""
import argparse
import json
import os
import struct
from pathlib import Path


def cells(data):
    if len(data) % 4:
        raise ValueError("длина свойства не кратна четырём")
    return list(struct.unpack(">" + "I" * (len(data) // 4), data))


def read_cells(path):
    return cells(path.read_bytes())


def number(words):
    value = 0
    for word in words:
        value = (value << 32) | word
    return value


def text_prop(path):
    return path.read_bytes().rstrip(b"\0").decode("ascii", "replace") if path.exists() else ""


def cell_count(node, prop, default):
    path = node / prop
    return read_cells(path)[0] if path.exists() else default


def ranges(node):
    parent = node.parent
    ac = cell_count(parent, "#address-cells", 2)
    sc = cell_count(parent, "#size-cells", 1)
    if not 0 < ac <= 4 or not 0 < sc <= 4:
        raise ValueError("неподдерживаемое число ячеек")
    words = read_cells(node / "reg")
    stride = ac + sc
    if len(words) % stride:
        raise ValueError("неполный reg")
    return [(number(words[i:i+ac]), number(words[i+ac:i+stride]))
            for i in range(0, len(words), stride)]


def contained(start, size, spans):
    return size > 0 and any(base <= start and start + size <= base + length
                            for base, length in spans if length > 0)


def inspect(root):
    result = {"errors": [], "blockers": [], "reserved": {}, "clocks": []}
    reserved = []
    for node in sorted((root / "reserved-memory").iterdir()):
        if not node.is_dir() or not (node / "reg").exists():
            continue
        try:
            spans = ranges(node)
        except (OSError, ValueError, IndexError) as exc:
            result["errors"].append(f"{node.name}: {exc}")
            continue
        reserved.extend(spans)
        if any(word in node.name.lower() for word in ("md", "modem", "ccci")):
            result["reserved"][node.name] = [[hex(a), hex(s)] for a, s in spans]

    raw = root / "chosen" / "ccci,modem_info_v2"
    if raw.exists():
        data = raw.read_bytes()
        if len(data) < 44:
            result["errors"].append("усечённый заголовок LK v2")
        else:
            base, size, err, version, count, flags, *_ = struct.unpack_from("<QIiiiI4i", data)
            result["lk"] = {"base": hex(base), "size": size, "error": err,
                            "version": version, "tags": count, "flags": flags,
                            "in_reserved": contained(base, size, reserved)}
            if not result["lk"]["in_reserved"] or not 0 < count <= 1024:
                result["errors"].append("некорректный диапазон или число тегов LK")
    else:
        result["errors"].append("нет ccci,modem_info_v2")

    md = root / "mddriver"
    if not md.is_dir():
        result["errors"].append("нет mddriver")
        return result
    result["md_status"] = text_prop(md / "status") or "okay"
    if result["md_status"] not in ("okay", "ok"):
        result["blockers"].append("узел mddriver выключен")
    if (md / "reg").exists():
        result["md_regs"] = [[hex(a), hex(s)] for a, s in ranges(md)]

    phandles = {}
    for folder, _, files in os.walk(root):
        for key in ("phandle", "linux,phandle"):
            if key in files:
                values = read_cells(Path(folder) / key)
                if values:
                    phandles[values[0]] = Path(folder)
    names = (md / "clock-names").read_bytes().rstrip(b"\0").split(b"\0") if (md / "clock-names").exists() else []
    words = read_cells(md / "clocks") if (md / "clocks").exists() else []
    i = 0
    while i < len(words):
        provider = phandles.get(words[i])
        if provider is None:
            result["errors"].append(f"неизвестный phandle часов {words[i]}")
            break
        n = cell_count(provider, "#clock-cells", 0)
        if n > 16 or i + 1 + n > len(words):
            result["errors"].append("неполный specifier часов")
            break
        index = len(result["clocks"])
        result["clocks"].append({"name": names[index].decode("ascii", "replace") if index < len(names) else "",
                                "provider": "/" + str(provider.relative_to(root)),
                                "status": text_prop(provider / "status") or "okay",
                                "args": words[i+1:i+1+n]})
        i += 1 + n
    disabled = sorted({clock["provider"] for clock in result["clocks"]
                       if clock["status"] not in ("okay", "ok")})
    result["blockers"].extend("поставщик часов выключен: " + p for p in disabled)
    if len(names) != len(result["clocks"]):
        result["errors"].append("число clock-names не совпадает с clocks")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dt", type=Path, default=Path("/sys/firmware/devicetree/base"))
    parser.add_argument("--strict", action="store_true",
                        help="код 1 при ошибках или препятствиях")
    args = parser.parse_args()
    try:
        result = inspect(args.dt)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.strict and (result["errors"] or result["blockers"]):
            raise SystemExit(1)
    except (OSError, ValueError, IndexError) as exc:
        parser.exit(2, f"Ошибка чтения DT: {exc}\n")


if __name__ == "__main__":
    main()
