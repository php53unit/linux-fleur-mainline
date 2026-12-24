#!/bin/bash
# Локальный аудит и модель в QEMU virt. Телефон, USB и разделы не используются.
set -euo pipefail
umask 077
lab=$(cd "$(dirname "$0")" && pwd)
xiaomi=$(realpath -e "$1")
mtk=$(realpath -e "$2")
lk=$(realpath -e "$3")
preloader=$(realpath -e "$4")
archive=$(realpath -e "$5")
image=$(realpath -e "$6")
dt=$(realpath -e "$7")
out=$(realpath -e "$8")
[[ $# == 8 && -d "$out" && -z $(ls -A "$out") ]]
python3 -B "$lab/source382.py" "$xiaomi" "$mtk" "$lk" "$preloader"
python3 -B "$lab/audit382.py" "$archive"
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
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -O2 -static "$lab/model382.c" -o model382
printf 'dir /dev 0755 0 0\nnod /dev/console 0600 0 0 c 5 1\nfile /init %s/model382 0700 0 0\n' "$out" >guest.list
"$KDIR/usr/gen_init_cpio" -t 1797379200 guest.list | gzip -n >guest.gz
timeout -k 3 60 qemu-system-aarch64 -L "$QEMU_SHARE" -cpu cortex-a55 -accel tcg \
    -smp 2 -m 8448M -nodefaults -display none -monitor none -serial stdio -nic none \
    -kernel Image -machine virt,gic-version=3 -dtb "$dt" -initrd guest.gz \
    -append 'console=ttyAMA0 panic=-1 mem=8192M rdinit=/init' >guest.log 2>&1
grep -q 'V382_BOARD req=00000 ack=50000 ccif=0' guest.log
grep -q 'V382_SEQ preack=50000 new=06000' guest.log
grep -q 'V382_DRIVER off=56000:56000 on=00000:00000 cleared=00000:50000' guest.log
grep -q 'V382_MODEL states=32 scenarios=9 fails=0' guest.log
grep -q 'reboot: Power down' guest.log
if grep -E 'V382_FAIL|Kernel panic|BUG:|WARNING: CPU|Oops:|Call trace:' guest.log; then exit 1; fi
echo QEMU_V382_OK
