#!/usr/bin/env python3
"""Проверить разбор runtime без вывода полезной нагрузки."""
import importlib.util
from pathlib import Path
import struct

spec = importlib.util.spec_from_file_location("summary", Path(__file__).with_name("ccci-runtime-summary.py"))
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
data = bytearray()
for i in range(64):
    payload = b"secret!!" if i == 0 else b""
    data.extend(struct.pack("<BB2sI", i, 0x12, b"\0\0", len(payload)))
    data.extend(payload)
data.extend(bytes((-len(data)) % 16))
rows = []
for offset in range(0, len(data), 16):
    words = struct.unpack_from("<4I", data, offset)
    rows.append(f"{offset:03X}: " + " ".join(f"{v:08X}" for v in words))
log = b"AP runtime data\nBase:123\n" + "\n".join(rows).encode()
result = module.summarize(log)
assert len(result) == 64 and result[0] == (0, 2, 1, 8)
for invalid in (b"", log[:100], log.replace(b"010:", b"020:", 1)):
    try:
        module.summarize(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("Повреждённый дамп принят")
