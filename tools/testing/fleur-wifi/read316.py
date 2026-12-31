"""Проверяем только обезличенные поля трёх разных архивных опытов."""
from pathlib import Path
import sys

archive, lab = map(Path, sys.argv[1:])
for version, fields in {
    2: ("calls=16 result=unknown reason=command_echo read_code=2 conn27_hits=8 wifi18_hits=8",),
    3: ("calls=16 result=unknown reason=unconfirmed", "region=27 sa=0x0 ea=0x0 apc0=0x00000000 apc1=0x00000000",
        "region=18 sa=0x0 ea=0x0 apc0=0x00000000 apc1=0x00000000"),
    4: ("calls=8 result=control_match reason=exact", "region=31 sa=0x0 ea=0x3ffff apc0=0x00000000 apc1=0x00000000"),
}.items():
    data = (archive / f"slot-b-v18-wifi-emi-v{version}/tests/board.txt").read_text()
    if any(field not in data for field in fields):
        raise SystemExit(f"v{version} snapshot mismatch")

p = Path("emi/miel-emi.c")
s = p.read_text().replace("static int exchange264(", (lab / "read316.h").read_text() + "\nstatic int exchange264(")
s = s.replace("rx->apc ^= BIT(31);", "return check316();")
p.write_text(s)
p = Path("expected.txt")
line = "MIEL19 V313 region=18 rc=-5"
p.write_text(p.read_text().replace(line, "MIEL19 V316 echo=reject zero=reject control=separate model=match lock=unknown\n" + line))
