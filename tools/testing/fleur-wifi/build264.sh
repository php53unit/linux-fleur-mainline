#!/bin/bash
# Изолированная проверка неизменённого Gen4m v19. Нужны локальные комплекты.
set -euo pipefail
umask 077
archive=$(realpath -e "$1")
work=$(realpath -e "$2")
out=$(realpath -e "$3")
test -z "$(ls -A "$out")"
: "${KDIR:?}" "${QEMU_SHARE:?}"
kit="$archive/slot-b-v19-wifi"
(cd "$kit" && sha256sum --quiet -c - <<'SUMS'
75544e72035ace8c481ed806d1a055a44c02328a594b2b01e6c25ee504df151c  tests/ram.sha256
b9c9750d9ce86649d5c0d0992eca293e17bd2c62f77050b8032960ec4bd8df58  vm-init
4612fb041884dda25f430dac9d8a343f9647f666947c173cdd413f44a725263d  expected.txt
0c46e4d97dfc0f26a641d585ab588721a0447dee8a3bbe5eedd0c0d85a612ed2  src/lab/once.c
SUMS
)
(cd "$work/stage" && sha256sum --quiet -c "$kit/tests/ram.sha256")
echo "f9c53897e33d53f8c6b39d3bb224a94f553ec6ec322613e48bc643c5fc6870c8  $work/emi/miel-emi.c" | sha256sum -c -
echo "20bd515f392263788a1db3b39a1ba517af38d3964310ce187e6ae3b709bcf02b  $kit/run-vm.sh" | sha256sum -c -
cd "$out"
mkdir -p emi lab pwrap refs/xiaomi/include/memory/mediatek src/lab
cp "$work"/emi/{Makefile,*.h,miel-emi.c,wmt.symvers} emi/
cp "$work"/pwrap/*.h pwrap/
cp "$work/refs/xiaomi/include/memory/mediatek/emi.h" refs/xiaomi/include/memory/mediatek/
cp "$work/lab/vm-pmic.ko" lab/
mkdir stage
while read -r digest name; do
    cp "$work/stage/$name" stage/
done <"$kit/tests/ram.sha256"
cp "$kit"/{vm-init,expected.txt,run-vm.sh} .
cp "$kit/src/lab/once.c" src/lab/
python3 - <<'PY'
from pathlib import Path
p = Path("emi/miel-emi.c")
src = p.read_text().replace("if (!of_chosen ||", "if (!vm || !of_chosen ||")
hook = "int mtk_emimpu_set_protection("
src = src.replace(hook, """static struct miel_packet groups264[2];
static unsigned int received264;

/* Только модель региона 27. До записи группы Wi-Fi всегда отказываем. */
static int exchange264(struct miel_transport *bus, const struct miel_packet *tx,
                       struct miel_packet *rx)
{
	unsigned int id = tx->start >> 24, group = tx->end >> 24;

	if (id == 18 && received264 == 2 && group == 1) {
		pr_info("MIEL19 V264 conn_groups=2 wifi_region=18 refused=1\\n");
		return -EACCES;
	}
	if (id != 27 || received264 >= 2 || group != 1 - received264)
		return -EPROTO;
	groups264[group] = *tx;
	*rx = groups264[group];
	received264++;
	return 0;
}

static struct miel_transport bus264 = { .exchange = exchange264 };

""" + hook)
src = src.replace("miel_submit(&bounds, r, NULL)", "miel_submit(&bounds, r, &bus264)")
p.write_text(src.replace("transport=none", "transport=ram264"))
p = Path("vm-init")
p.write_text(p.read_text().replace("reject_gen4m 95", "reject_gen4m 13"))
p = Path("expected.txt")
p.write_text(p.read_text().replace("transport=none", "transport=ram264").replace(
    "Gen4m WMT_EMI27=-95 before_wiphy=1", "V264 conn_groups=2 wifi_region=18 refused=1"))
PY
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS="$out/emi/wmt.symvers" W=1 KCFLAGS=-Werror modules
cp emi/miel-emi.ko stage/
(cd stage && sha256sum -- * > SHA256SUMS)
cmp "$work/stage/wlan_drv_gen4m.ko" stage/wlan_drv_gen4m.ko
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
test "$(grep -c 'GEN4M_INIT errno=13' vm/vm.log)" = 2
echo V264_OK
