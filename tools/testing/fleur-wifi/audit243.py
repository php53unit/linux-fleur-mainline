"""Сверка условий допуска канала PMIC в локальном комплекте v65."""
import hashlib
from pathlib import Path
import re
import sys

base = Path(sys.argv[1])
ctrl = base / "sspm/miel-sspm-ctrl.c"
for file, digest in (
    (ctrl, "657dc794487f86349d60ce315c0eba999a2ed9cc46e47d7f6f5bf7812dbae03e"),
    (base / "build65/miel-sspm-ctrl.ko", "109b7da1507775dd70dbaaa40c6933d441dc8fa14ad025b33489d98603bcadc8"),
):
    if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
        raise SystemExit("V243_VERSION")

source = ctrl.read_text(encoding="utf-8")
startup = source.split("static int startup(", 1)[1].split("static void shutdown(", 1)[0]
for step in ("!route56(", "!smp_load_acquire(&c->published)", "return -EACCES;",
             "WRITE_ONCE(c->published, false)", "!evidence56(c)", "return -EACCES;",
             "owner_take(", "open_wire52("):
    if step not in startup:
        raise SystemExit("V243_STARTUP")
    startup = startup.split(step, 1)[1]
if "c->bus && c->bus->pmic_fresh &&" not in source:
    raise SystemExit("V243_FRESH")
# Это поиск явных назначений в исходниках, не анализ произвольных алиасов.
for file in ctrl.parent.iterdir():
    if file.suffix in (".c", ".h") and re.search(
            r"(?:->|\.)(?:bus|pmic_fresh)\s*=(?!=)", file.read_text(encoding="utf-8")):
        raise SystemExit("V243_ASSIGNMENT")
vm = (base / "vm-sspm/cycle56.h").read_text(encoding="utf-8")
if "c->bus = &ops56;" not in vm or "ops56.pmic_fresh = fresh56;" not in vm:
    raise SystemExit("V243_VM")
print("V243_CTRL direct_assignments=0 virtual_provider=1 consumed_before_evidence=1")
