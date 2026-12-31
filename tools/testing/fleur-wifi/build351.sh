# Два независимых варианта. В образ входит только нативный наблюдатель.
python3 "$lab/source350.py" "${TEE321:?}" 322
for target in native guest; do
    dir="$out/v343/${target}351"
    mkdir -p "$dir"
    cp v343/native343/{read.h,board.h,slot-b.h,board340.inc,miel-wmt-memory.h} "$dir/"
    cp "$lab"/{lease342.h,context341.h,owner342.h,emi340.h,virt340.h} "$dir/"
    cp "$lab/miel-preflight339.c" "$dir/miel-observe351.c"
    printf 'obj-m := miel-observe351.o\nccflags-y += -DEMI340 -DEMI342 -DOBSERVE351\n' >"$dir/Makefile"
    if [[ $target == guest ]]; then echo 'ccflags-y += -DVIRT340' >>"$dir/Makefile"; fi
    make -s -C "$KDIR" M="$dir" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror KBUILD_EXTRA_SYMBOLS="$out/v343/emi/wmt.symvers" modules
    aarch64-linux-gnu-objdump -dr "$dir/miel-observe351.ko" >"$dir/dis"
    if grep -Eq 'miel_gps_guard|__symbol_get|regulator_enable|clk_prepare_enable|ioremap' "$dir/dis"; then exit 1; fi
done
grep -q __arm_smccc_smc v343/native351/dis
if grep -Eq '\s(smc|hvc)\s|smccc' v343/guest351/dis; then exit 1; fi
sed -i 's/miel-preflight343/miel-observe351/' once344.c
sed -i 's/miel_preflight343/miel_observe351/' diag344
sed 's|/miel-preflight343.ko|/guest351.ko|;s/V19_VM_PREFLIGHT343/MIEL344/' v343/once343.c >guest351.c
aarch64-linux-gnu-gcc -static -O2 -Wall -Wextra -Werror guest351.c -o once351
