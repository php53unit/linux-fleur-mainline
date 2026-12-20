# SPDX-License-Identifier: GPL-2.0-only
from pathlib import Path
import sys

root = Path(sys.argv[1])
src = root / "slot-b-v53-wifi/src"
base = (src / "consys/owner32.h").read_text()
seq = (src / "consys/sequence.h").read_text()
hdr = (src / "consys/miel-consys.h").read_text()
native = (src / "pwrap/native32.h").read_text()
if "reset_control_status(n->o->reset) != 1" not in native or ".inherited = true" not in native:
    raise SystemExit("reset")
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print(base[base.index("static inline bool baseline32"):base.index("#endif")].rstrip())
print(hdr[hdr.index("enum cs_profile"):hdr.index("/* Ответ")].strip())
print(hdr[hdr.index("enum cs_fact"):hdr.index("/* Снимок")].strip())
print("struct cs_status;\nstruct cs_vcn;")
print(seq[seq.index("enum cs_area"):seq.index("struct cs_patch")].rstrip())
keys = "vcn18 vcn28 vcn33 reset12 domain req ack ccif_gated bt33 wifi33".split()
print("static const int resources250[][10] = {")
for version, path, count in [(37, "checks/board.log", 5), (39, "checks/board.log", 5), (55, "pmic.log", 2)]:
    log = (root / f"slot-b-v{version}-wifi" / path).read_text()
    if version == 55 and "V21_REGULATOR_RESET_OK" not in log:
        raise SystemExit("vm")
    rows = [line for line in log.splitlines() if line.startswith("MIEL_V21 ")]
    if len(rows) != count:
        raise SystemExit(path)
    for row in rows:
        fields = dict(x.split("=") for x in row.split()[1:])
        if fields["pmic_owner"] != "unknown" or fields["rf_allowed"] != "0":
            raise SystemExit("ownership")
        values = [int(fields[k], 16 if k in ("req", "ack") else 10) for k in keys]
        print("\t{ " + ", ".join(map(hex, values)) + " },")
print("};")
