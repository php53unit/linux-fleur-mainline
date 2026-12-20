# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import re
import sys

root = Path(sys.argv[1]) / "slot-b-v53-wifi/src/pwrap"
def read(name, digest):
    raw = (root / name).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise SystemExit(name)
    return raw.decode()

owner = read("owner46.h", "db41b290e2d2dda61278e0041134600dec1cb689a5eb224a5509dd54c9634f7a")
grant = read("grant48.h", "5d16d27592d62355643906527b79c4ae09699ff4c9523e2ad398b3fbb104d990")
adapter = read("adapter49.h", "d727aace0e5cc6127030fa0a871a0a3d6b999028bb81de87b332161951e9d2b1")
# Сохраняем путь authority, подменяем чтения PMIC и отключаем запасной IPI.
src = owner[owner.index("struct lease46 {"):owner.index("static int stable46")]
src += owner[owner.index("static int change46"):owner.index("/* В образе платы")]
src = src.replace('#include "grant48.h"', grant[grant.index("struct request48"):].rstrip())
src = src.replace('#include "adapter49.h"', adapter[adapter.index("static int reserve49"):].rstrip())
src = re.sub(r'\b(lock46|owner46|caller48)\b', r'\1_254', src)
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print(src.rstrip())
