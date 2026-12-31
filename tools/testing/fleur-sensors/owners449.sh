#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Сборка в отдельном каталоге с теми же исходниками, что и у v22.
set -euo pipefail
src=$(cd "$(dirname "$0")" && pwd)
kernel=$(realpath -e "$1")
original=$(realpath -e "$2")
out=$(realpath -m "$3")
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- LOCALVERSION=
cd "$original"
sha256sum -c - <<'HASH'
8b14b358dbbd80401aee9705a78d6fd147b0ef27ca50ea3ddd2659eaf3b29210  kernel/clk/infra-view.h
2d8e9fae367b37ae9988731cc29644a8f02a70f8e6adc9aabb554aef5f4ea478  kernel/clk/usb-health.h
483815bec47d618a0d032c5a3c5af45bb6f9fe8c75f762096cd3e09c0aa65a5a  kernel/clk/miel-usb-clocks.c
c3e8b6d97d0e4a1aa27856dfdcde2829d7d1db4390aad0700cc5aad574ab219d  pwrap/miel-pwrap.c
HASH
mkdir "$out"
find . -type f -name '*.h' ! -path './refs/*' -exec cp --parents {} "$out" \;
cp --parents pwrap/miel-pwrap.c kernel/clk/miel-usb-clocks.c "$out"
cd "$out"
ln -s "$original/refs" refs
# Два читателя используют разные блокировки. Только при публикации
# и снятии указателя нужны обе, всегда в порядке INFRA, затем SCP.
sed -i -e '/^static DEFINE_MUTEX(infra_lock);$/a static DEFINE_MUTEX(scp_lock449);' \
       -e '/guard(mutex)(&infra_lock);$/a\	guard(mutex)(\&scp_lock449);' kernel/clk/infra-view.h
test "$(grep -Fc 'guard(mutex)(&scp_lock449);' kernel/clk/infra-view.h)" = 2
cp "$src/clk449.inc" kernel/clk/
cp "$src/power449.inc" pwrap/
# Сохраняем единственный опрос TOPSTATUS в общем владельце MT6366.
cp "$src/../fleur-power/power-key.h" pwrap/
echo '#include "clk449.inc"' >> kernel/clk/miel-usb-clocks.c
echo '#include "power449.inc"' >> pwrap/miel-pwrap.c
echo 'obj-m := kernel/clk/miel-usb-clocks.o pwrap/miel-pwrap.o' > Makefile
make -s -C "$kernel" M="$out" -j4 modules
for d in kernel/clk/miel-usb-clocks pwrap/miel-pwrap; do
    diff -u <(modinfo -F depends "$original/$d.ko") <(modinfo -F depends "$out/$d.ko")
    diff -u <(aarch64-linux-gnu-nm "$original/$d.ko" | awk '/__ksymtab_/ {print $3}'|sort) \
        <(aarch64-linux-gnu-nm "$out/$d.ko" | awk '/__ksymtab_/ && !/miel_scp_.*449/ {print $3}'|sort)
    modinfo -F vermagic "$out/$d.ko"
done
