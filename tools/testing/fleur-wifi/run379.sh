#!/bin/bash
# Локальный отчёт проверяем до запуска модели. В гостя не передаём данные телефона.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
out=$(realpath -e "$5")
[[ -d "$out" && -z $(ls -A "$out") ]]
python3 -B "$lab/source324.py" "$REFS/mtk.tar.gz"
python3 -B "$lab/source379.py" "$1" "$REFS/mtk.tar.gz" "$2"
image=$(realpath -e "$3")
dt=$(realpath -e "$4")
cd "$out"
PYTHONPATH="$lab" python3 -B - "$image" <<'PY'
import gzip
from hashlib import sha256
from pathlib import Path
import sys
from boot352 import unpack
from ready352 import PINS

blob = Path(sys.argv[1]).read_bytes()
if sha256(blob).hexdigest() != PINS[378]:
    raise SystemExit("v378")
Path("Image").write_bytes(gzip.decompress(unpack(blob)[0]))
PY
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -O2 -static "$lab/gate379.c" -o gate379
printf 'dir /dev 0755 0 0\nnod /dev/console 0600 0 0 c 5 1\nfile /init %s/gate379 0700 0 0\n' "$out" >guest.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 guest.list | gzip -n >guest.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image -machine virt,gic-version=3 -dtb "$dt" -initrd guest.gz \
    -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/init' >guest.log 2>&1
grep 'V379_RANGES cases=9 zero=blocked' guest.log
grep 'V379_MODEL cases=16384' guest.log
grep 'V379_BASELINE control31=match prep27=0 prep18=0 writes=0 power=denied' guest.log
grep -q 'reboot: Power down' guest.log
if grep -E 'V379_FAIL|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest.log; then exit 1; fi
echo QEMU_V379_OK
