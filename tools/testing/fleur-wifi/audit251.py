# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import sys

src = Path(sys.argv[1]) / "slot-b-v53-wifi/src/scpsys/restore47.h"
data = src.read_bytes()
if sha256(data).hexdigest() != "b4558fd19527d01b224aa938aaccc68c211832cbeb22cbd49ce317c6dd0092d0":
    raise SystemExit("restore47.h")
# Подменяем только обращения к регулятору. Блокировки и очередь остаются в ядре.
print(data.decode().replace("regulator_", "sim251_").rstrip())
