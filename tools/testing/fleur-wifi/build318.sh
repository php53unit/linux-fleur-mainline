# Аппаратный объект остаётся вне stage. Проверяем наличие SMC только в нём.
cp "$lab"/{emi318.h,native318.h,native318.c,virt318.h} emi/
if [[ "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    cp "$lab"/{start331.h,virt331.h} emi/
    echo '#include "start331.h"' >>emi/native318.c
fi
if [[ "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build332.sh"; fi
if [[ "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build333.sh"; fi
if [[ "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    cp "$lab"/{mcu334.h,virt334.h} emi/
    echo '#include "mcu334.h"' >>emi/native318.c
fi
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror native318.o
aarch64-linux-gnu-objdump -d emi/native318.o >native318.dis
grep -Fq "__arm_smccc_smc" native318.dis
sed -i '/^static int exchange264(/i #include "virt318.h"
s/rx->apc \^= BIT(31);/return check318();/' emi/miel-emi.c
sed -i '/^MIEL19 V313 region=18 rc=-5/i MIEL19 V318 model=10 groups=4 reads=128 retry=blocked native=off' expected.txt
if [[ "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    cp "$lab/owner319.h" emi/
    sed -i '/^static int check318/i #include "owner319.h"
    /pr_info("MIEL19 V318/i\	if (check319()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V319 changed=4 initial=4 missing=5 lock=2 replay=blocked' expected.txt
fi
if [[ "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    gps="$work/check/vendor/mediatek/kernel_modules/connectivity/gps/gps_emi.c"
    echo "7a62c532f1214612fe259c6296c7780fa17ee428b9d263a735ae66c9241a7b71  $gps" | sha256sum -c -
    report="$archive/slot-b-v18-wifi-emi-v7/tests/board.txt"
    grep -q '^source=board version=7 calls=24 result=unknown .*gps_active=unknown .*lock=unknown' "$report"
    for id in 18 27 29; do
        grep -q "^region=$id sa=0x0 ea=0x0 apc0=0x00000000 apc1=0x00000000 " "$report"
    done
    cp "$lab/overlap320.h" emi/
    sed -i '/^static int check318/i #include "overlap320.h"
    /pr_info("MIEL19 V318/i\	if (check320()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V320 pages=16 conflicts=32 priorities=3 gps=5 lock=5' expected.txt
fi
if [[ "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/stock321.py" "${TEE321:?}" "$mode"
    cp "$lab/split321.h" emi/
    sed -i '/^static int check318/i #include "split321.h"
    /pr_info("MIEL19 V318/i\	if (check321()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V321 snapshots=3 identical=1 apc_bits=24 confirmed=1 denied=2' expected.txt
fi
if [[ "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    grep -Eq '^#define MTK_EMIMPU_READ[[:space:]]+2$' refs/xiaomi/include/memory/mediatek/emi.h
    grep -q '^source=board version=2 calls=16 .*read_code=2 conn27_hits=8 wifi18_hits=8' \
        "$archive/slot-b-v18-wifi-emi-v2/tests/board.txt"
    cp "$lab/observe322.h" emi/
    sed -i '/^static int check318/i #include "observe322.h"
    /pr_info("MIEL19 V318/i\	if (check322()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V322 equal=256 ambiguous=32 reverse=32 lock_views=2 writes=0' expected.txt
fi
if [[ "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    cp "$lab/plan323.h" emi/
    sed -i '/^static int check318/i #include "plan323.h"
    /pr_info("MIEL19 V318/i\	if (check323()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V323 orders=24 transitions=0 unchanged=24 evidence=1/256 writes=0' expected.txt
fi
if [[ "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source324.py" "${REFS:?}/mtk.tar.gz"
    cp "$lab/startup324.h" emi/
    sed -i '/^static int check318/i #include "startup324.h"
    /pr_info("MIEL19 V318/i\	if (check324()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V324 existing=6 unknown=1 blocked=15 timeout=closed legacy=1' expected.txt
fi
if [[ "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source325.py" "$REFS/mtk.tar.gz"
    cp "$lab/idle325.h" emi/
    sed -i '/^static int check318/i #include "idle325.h"
    /pr_info("MIEL19 V318/i\	if (check325()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V325 off_error=2 retry_without_command=2 admitted=1/256 late_loss=6' expected.txt
fi
if [[ "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source326.py" "$REFS/mtk.tar.gz" "$work"
    cp "$lab/preserve326.h" emi/
    sed -i '/^static int check318/i #include "preserve326.h"
    /pr_info("MIEL19 V318/i\	if (check326()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V318/i MIEL19 V326 full=both prefix=log narrow=preserved checked=5242880 guards=8' expected.txt
fi
if [[ "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source327.py" "$REFS/mtk.tar.gz" "${LAUNCHER327:?}"
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror "$lab/layout327.c" -o layout327
    sed -i '/^file \/load-once/a file /layout327 $root/layout327 0700 0 0' run-vm.sh
    sed -i '0,/^sha256sum -c SHA256SUMS/s|^sha256sum -c SHA256SUMS.*|&\n/layout327|' vm-init
    sed -i '1i V19_VM_LAYOUT327 profiles=2 writes=8 cal=10 log=wifi_only gps=preserved' expected.txt
fi
if [[ "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source328.py" "$REFS/mtk.tar.gz"
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -I. "$lab/cold328.c" -o cold328
    sed -i '/^file \/load-once/a file /cold328 $root/cold328 0700 0 0' run-vm.sh
    sed -i '/^\/layout327$/a /cold328' vm-init
    sed -i '1a V19_VM_COLD328 cold=cal_then_backup backup_failure=nonfatal address=unknown gps=preserved ready=0' expected.txt
fi
if [[ "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source329.py" "$REFS/mtk.tar.gz" "$work"
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -I. "$lab/nolog329.c" -o nolog329
    sed -i '/^file \/load-once/a file /nolog329 $root/nolog329 0700 0 0' run-vm.sh
    sed -i '/^\/cold328$/a /nolog329' vm-init
    sed -i '2a V19_VM_NOLOG329 stock_clear=2 isolated=2 stale=blocked gps=preserved' expected.txt
fi
if [[ "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source330.py" "$REFS/mtk.tar.gz" stage
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -I. "$lab/idle330.c" -o idle330
    sed -i '/^file \/load-once/a file /idle330 $root/idle330 0700 0 0' run-vm.sh
    sed -i '/^\/nolog329$/a /idle330' vm-init
    sed -i '3a V19_VM_IDLE330 profiles=2 cases=12 stale=accepted write=undetected timeout_reads=42' expected.txt
fi
if [[ "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    sed -i '/^static int check318/i #include "virt331.h"
    /reads = reads318;/i\		if (!fault318 && check331(\&adapter.session)) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V331 cases=15 stages=4 ready=1 retry=blocked stop_fault=held' expected.txt
fi
if [[ "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    grep -Fq miel_pwrap_view_begin native318.dis
    aarch64-linux-gnu-ld -r emi/native318.o link332/pwrap/miel-pwrap.o -o link332/control.o
    aarch64-linux-gnu-nm link332/control.o >link332/symbols
    grep -q ' T miel_pwrap_view_begin$' link332/symbols
    sed -i '/^static int check318/i #include "virt332.h"
    /reads = reads318;/i\		if (!fault318 && check332(\&adapter.session)) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V332 cases=7 on=5 off=3 fenced=2' expected.txt
fi
if [[ "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    grep -q ' t run333$' link332/symbols
    sed -i '/^static int check318/i #include "virt333.h"
    /reads = reads318;/i\		if (!fault318 && check333(\&adapter.session)) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V333 cases=7 cycle=1 refused=2 held=4' expected.txt
fi
if [[ "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    grep -q ' t run334$' link332/symbols
    for op in assert deassert status; do
        grep -q " U reset_control_${op}$" link332/symbols
    done
    sed -i '/^static int check318/i #include "virt334.h"
    /reads = reads318;/i\		if (!fault318 && check334(\&adapter.session)) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V334 cases=12 fresh=1 stale=blocked held=2' expected.txt
fi
if [[ "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source335.py" "$work"
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -I. "$lab/event335.c" -o event335
    sed -i '/^file \/load-once/a file /event335 $root/event335 0700 0 0' run-vm.sh
    sed -i '/^\/idle330$/a /event335' vm-init
    sed -i '4a V19_VM_EVENT335 replay=accepted header=8 address=4 short=16 errors=2 lpbk=requires_on echo=compared' expected.txt
fi
if [[ "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source336.py" "$KDIR"
    aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror -I. "$lab/chain336.c" -o chain336
    sed -i '/^file \/load-once/a file /chain336 $root/chain336 0700 0 0' run-vm.sh
    sed -i '/^\/event335$/a /chain336' vm-init
    sed -i '5a V19_VM_CHAIN336 cases=11 identical_pairs=2 delayed=denied reuse=accepted proof=absent' expected.txt
fi
if [[ "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source337.py" "$kit"
    cp "$lab/virt337.h" emi/
    sed -i '/^static int check318/i #include "virt337.h"
    /reads = reads318;/i\		if (!fault318 && check337()) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V337 cases=34 drop=20 protect=8 power=4 fresh=1 stale=blocked' expected.txt
fi
if [[ "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    python3 "$lab/source338.py" "$REFS/mtk.tar.gz"
    cp "$lab/virt338.h" emi/
    sed -i '/m.reg.*0x1c66.*\&= 0x3fff;/a\		if (n == 7 \&\& m.fault == STUCK_EN) m.reg[0x1c66 / 2] |= BIT(15);\n		if (n == 7 \&\& m.fault == STUCK_STB) m.reg[0x1c66 / 2] |= BIT(14);' emi/virt332.h
    sed -i '/^static int check318/i #include "virt338.h"
    /reads = reads318;/i\		if (!fault318 && check338(\&adapter.session)) return -EINVAL;' emi/virt318.h
    sed -i '/^MIEL19 V319/i MIEL19 V338 cases=8 retention=3 fresh=3 stale=3 off_blocked=2' expected.txt
fi
if [[ "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build339.sh"; fi
if [[ "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build340.sh"; fi
