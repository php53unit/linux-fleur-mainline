# SPDX-License-Identifier: GPL-2.0-only
import hashlib
from pathlib import Path
import re
import subprocess
import sys

root = Path(sys.argv[1])
ko = root / "build65/miel-sspm-ctrl.ko"
src = root / "sspm/transport58.c"
for path, digest in (
    (ko, "109b7da1507775dd70dbaaa40c6933d441dc8fa14ad025b33489d98603bcadc8"),
    (src, "625960f64c6c0f070092c0f50f2034e6c1871e76eece0040f0f3b44aaaa9c0e3"),
):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise SystemExit(path.name)
asm = subprocess.check_output(["aarch64-linux-gnu-objdump", "-dr", ko], text=True)
rel = subprocess.check_output(["aarch64-linux-gnu-readelf", "-rW", ko], text=True)
if asm.count("<run59>") != 1 or "0000000000004c00 <run59>:" not in asm:
    raise SystemExit("run59")
if re.search(r"run59|\.text \+ 4c00\b", rel):
    raise SystemExit("relocation")
for caller, target in (("run59", "board58"), ("board58", "trial58")):
    block = asm.split("<" + caller + ">:", 1)[1].split("\n\n")[0]
    if not re.search(r"R_AARCH64_CALL26\s+" + target, block):
        raise SystemExit(target)
s = src.read_text(encoding="utf-8")
# Проверяем порядок до первого чтения регистров и до отправки.
clean = s[s.index("return p->owns"):s.index("!(readl(p->set")]
gate = s[s.index("if (!p || !token"):s.index("rc = dispatch59(p, false, init);")]
print("/* SPDX-License-Identifier: GPL-2.0-only */")
print("static bool clean58(struct port58 *p)\n{\n\t" + clean.rstrip() + " idle245(p);\n}")
print("static int gate245(struct port58 *p, u32 token)\n{\n\t" + gate + "return 0;\n}")
