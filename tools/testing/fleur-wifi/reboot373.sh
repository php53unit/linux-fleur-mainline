#!/bin/bash
# Изолированная проверка ядра и initramfs из готового образа, без USB и дисков.
set -euo pipefail
lab=$(cd "$(dirname "$0")" && pwd)
args=$(python3 - "$1" <<'PY'
from pathlib import Path
import sys
print(Path(sys.argv[1]).read_bytes()[64:576].split(b"\0")[0].decode())
PY
)
vm=(-L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg -smp 2 -m 8448M -no-reboot
    -nodefaults -display none -monitor none -serial stdio -nic none -kernel Image344
    -machine virt,gic-version=3 -dtb "$2")
timeout -k 3 125 qemu-system-aarch64 "${vm[@]}" -initrd ram344.gz \
    -append "$args console=ttyAMA0 androidboot.slot_suffix=_b" >limit373.log 2>&1
grep -q 'MIEL373 LIMIT=90' limit373.log
grep -q 'MIEL-USB NO_UDC' limit373.log
grep -q 'reboot: Restarting system' limit373.log
if grep -E 'Kernel panic|BUG:|Oops:|can.t open|not found' limit373.log; then exit 1; fi
# Проверяем время гостя, поскольку скорость TCG зависит от нагрузки ПК.
python3 - <<'PY'
from pathlib import Path
import re
s = Path("limit373.log").read_text()
def stamp(event):
    return float(re.search(r"\[\s*(\d+\.\d+)\] " + event, s)[1])
elapsed = stamp("reboot: Restarting system") - stamp("Run /init as init process")
if not 90 <= elapsed < 100:
    raise RuntimeError(elapsed)
print(f"V373_LIMIT_OK seconds={elapsed:.2f}")
PY
printf 'file /test372 %s/test372 0700 0 0\n' "$lab" >extra373.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 extra373.list | gzip -n >extra373.gz
cat ram344.gz extra373.gz >vm373.gz
timeout -k 3 40 qemu-system-aarch64 "${vm[@]}" -initrd vm373.gz \
    -append "${args/rdinit=\/init/rdinit=\/test372} console=ttyAMA0" >panic373.log 2>&1
grep -q 'V372_VIRT panic=5 watchdog=absent' panic373.log
grep -q 'Kernel panic - not syncing: Attempted to kill init! exitcode=0x00000000' panic373.log
grep -q 'Rebooting in 5 seconds' panic373.log
echo V373_PANIC_OK
