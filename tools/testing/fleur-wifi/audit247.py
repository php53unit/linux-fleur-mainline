# SPDX-License-Identifier: GPL-2.0-only
from hashlib import sha256
from pathlib import Path
import re
import sys

root = Path(sys.argv[1])
src = (root / "slot-b-v77-wifi/sspm/vcn77.h").read_bytes()
decoder = root / "slot-b-v53-wifi/src/consys/miel-consys-preflight.c"
if sha256(src).hexdigest() != "271a54fc47b25b3f7f30b5877449e387e2bfaac1163a23319a484282cbb45374":
    raise SystemExit("vcn77.h")
if sha256(decoder.read_bytes()).hexdigest() != "3d9b9cce09f8b2337155ec85989882870f51d5cec21a137df4e212a8ffa02c00":
    raise SystemExit("preflight")
s = src.decode()
masks = [int(x, 16) for x in re.findall(r"PF_PMIC,\s+0x[\da-f]+, (0x[\da-f]+)", decoder.read_text())[:5]]
if masks != [3, 15, 14, 0xc000, 0xf0f]:
    raise SystemExit("masks")
rows = []
for line in (root / "slot-b-v55-wifi/samples.log").read_text().splitlines():
    if not line.startswith("MIEL_CONSYS_V2 source=board "):
        continue
    pairs = [t.split("=", 1) for t in line.split()[1:]]
    d = dict(pairs)
    if len(d) != len(pairs) or any(d[k] not in ("0", "1") for k in ("request", "lp", "en", "stb")):
        raise SystemExit("fields")
    if any(not 0 <= int(d[k]) <= 15 for k in ("vosel", "vocal")):
        raise SystemExit("analog")
    # Восстанавливаем только опубликованные биты, без предположений об остальных.
    row = [int(d["request"]) | int(d["lp"]) << 1, int(d["op_en"], 16),
           int(d["op_cfg"], 16), int(d["en"]) << 15 | int(d["stb"]) << 14,
           int(d["vosel"]) << 8 | int(d["vocal"])]
    if any(v & ~m for v, m in zip(row, masks)) or d["protection"] != "mismatch":
        raise SystemExit("profile")
    if (d["protect"], d["ack"], d["domain"], d["pmic_owner"]) != ("00000", "50000", "off", "unknown"):
        raise SystemExit("bus")
    rows.append(row)
if len(rows) != 3:
    raise SystemExit("samples")
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print(s[s.index("enum reg77"):s.index("static const u16 addr77")].strip())
print("struct state77 { u16 word[NREG77]; };")
print(s[s.index("static bool off77"):s.index("/* До стабилизации")].strip())
print("static const u16 masks247[] = { " + ", ".join(map(hex, masks)) + " };")
print("static const struct state77 samples247[] = {")
for row in rows:
    print("\t{ .word = { " + ", ".join(map(hex, row)) + " } },")
print("};")
