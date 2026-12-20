#!/bin/bash
# Изолированная проверка Gen4m v19 и лабораторных вариантов. Нужны локальные комплекты.
set -euo pipefail
umask 077
mode=${4:-264}
[[ "$mode" == 264 || "$mode" == 265 || "$mode" == 266 || "$mode" == 267 || "$mode" == 268 || "$mode" == 269 || "$mode" == 270 || "$mode" == 273 || "$mode" == 275 || "$mode" == 278 || "$mode" == 307 || "$mode" == 308 || "$mode" == 309 || "$mode" == 310 || "$mode" == 311 || "$mode" == 312 || "$mode" == 313 || "$mode" == 314 || "$mode" == 315 || "$mode" == 316 || "$mode" == 317 || "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]
lab=$(cd "$(dirname "$0")" && pwd)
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
if [[ "$mode" == 308 || "$mode" == 309 || "$mode" == 310 || "$mode" == 311 ]]; then
    source "$lab/guest308.sh"
    exit 0
fi
python3 - "$mode" "$lab" <<'PY'
import sys
from pathlib import Path
p = Path("emi/miel-emi.c")
src = p.read_text().replace("if (!of_chosen ||", "if (!vm || !of_chosen ||")
hook = "int mtk_emimpu_set_protection("
src = src.replace(hook, """static struct miel_packet groups264[4];
static unsigned int received264;

/* В режиме 264 принимаем только регион 27. В 265 добавляем виртуальный регион 18. */
static int exchange264(struct miel_transport *bus, const struct miel_packet *tx,
                       struct miel_packet *rx)
{
	unsigned int id = tx->start >> 24, group = tx->end >> 24;

	if (!ACCEPT_WIFI && id == 18 && received264 == 2 && group == 1) {
		pr_info("MIEL19 V264 conn_groups=2 wifi_region=18 refused=1\\n");
		return -EACCES;
	}
	if (received264 >= 4 || id != (received264 < 2 ? 27 : 18) ||
	    group != 1 - (received264 % 2) ||
	    !!(tx->apc & BIT(31)) != (received264 == 3))
		return -EPROTO;
	groups264[received264] = *tx;
	*rx = groups264[received264];
	received264++;
	if (received264 == 4)
		pr_info("MIEL19 V265 conn_groups=2 wifi_groups=2 lock=1\\n");
	return 0;
}

static struct miel_transport bus264 = { .exchange = exchange264 };

""" + hook)
src = src.replace("miel_submit(&bounds, r, NULL)", "miel_submit(&bounds, r, &bus264)")
profile = sys.argv[1] in ("275", "278")
early = profile or sys.argv[1] == "270"
fixed = early or sys.argv[1] == "269"
verify = fixed or sys.argv[1] == "268"
axi = not profile and (verify or sys.argv[1] == "267")
if axi:
    src = src.replace("return miel_submit(&bounds, r, &bus264);", "return submit267(r);")
    adapter = (Path(sys.argv[2]) / "axi267.h").read_text()
    if verify:
        adapter = adapter.split("static int submit267(")[0] + (Path(sys.argv[2]) / "verify268.h").read_text()
    src = src.replace(hook, adapter + "\n" + hook)
    src = src.replace("static void __exit miel_emi_exit(void) {}",
                      "static void __exit miel_emi_exit(void) { platform_device_unregister(client267); }")
    src = src.replace('if (!ret)\n\t\tpr_info("MIEL19 memory=', 'if (!ret)\n\t\tret = add267();\n\tif (!ret)\n\t\tpr_info("MIEL19 memory=')
    if src.count("ret = add267();") != 1 or src.count("return submit267(r);") != 1:
        raise SystemExit("adapter267")
    if verify:
        src = src.replace("return submit267(r);", "return submit268(r);")
if profile:
    src = src.replace("static void __exit miel_emi_exit(void) {}",
                      r'static void __exit miel_emi_exit(void) { pr_info("MIEL19 V275 groups=%u\n", received264); }')
elif early:
    src = src.replace("platform_device_unregister(client267);",
                      'pr_info("MIEL19 V270 groups=%u\\n", received264); platform_device_unregister(client267);')
repeat = sys.argv[1] == "266"
full = sys.argv[1] not in ("264", "273", "307")
if repeat:
    src = src.replace("return miel_submit(&bounds, r, &bus264);", "return submit266(r);")
    src = src.replace(hook, (Path(sys.argv[2]) / "replay266.h").read_text() + "\n" + hook)
    if src.count("return submit266(r);") != 1 or src.count("return miel_submit(&bounds, r, &bus264);") != 1:
        raise SystemExit("submit266")
src = src.replace("ACCEPT_WIFI", "1" if full else "0")
p.write_text(src.replace("transport=none", "transport=ram264"))
p = Path("vm-init")
guest = """    test -z "$(ls /sys/class/ieee80211)"
    test ! -d /sys/bus/platform/drivers/wlan
    /load-once
    test -d /sys/module/wlan_drv_gen4m
    test ! -e /sys/class/net/wlan0
    test -n "$(ls /sys/class/ieee80211)"
    test -d /sys/bus/platform/drivers/wlan
    for link in /sys/bus/platform/drivers/wlan/*; do
        test ! -L "$link" || test "${link##*/}" = module
    done
    echo V19_VM_PHY=present_axi=unbound_wlan0=absent
    rmmod wlan_drv_gen4m
    test ! -d /sys/bus/platform/drivers/wlan
    test ! -d /sys/module/wlan_drv_gen4m"""
if axi:
    guest = guest.replace("    /load-once", "    test -d /sys/bus/platform/devices/CONNAC\n    /load-once")
    guest = guest.replace("    echo V19_VM_PHY", "    test ! -L /sys/bus/platform/devices/CONNAC/driver\n    echo V19_VM_PHY")
if verify and not fixed:
    guest = guest.replace('test ! -L "$link" ||', 'test "${link##*/}" = CONNAC || test ! -L "$link" ||')
    guest = guest.replace("test ! -L /sys/bus/platform/devices/CONNAC/driver",
                          "test -L /sys/bus/platform/devices/CONNAC/driver\n    test -L /sys/bus/platform/drivers/wlan/CONNAC")
    guest = guest.replace("axi=unbound", "axi=bound")
if early:
    guest = """    test -d /sys/bus/platform/devices/CONNAC
    reject_gen4m 19
    test ! -d /sys/bus/platform/drivers/wlan
    test ! -L /sys/bus/platform/devices/CONNAC/driver"""
if profile:
    guest = "    reject_gen4m 19\n    test ! -d /sys/bus/platform/drivers/wlan"
init = p.read_text()
if repeat:
    init = init.replace("for pass in 1 2;", "for pass in 1 2 3;").replace(
        "    for mod in miel-emi miel-diag", '    insmod ./miel-emi.ko replay266="$pass"\n    for mod in miel-diag')
    guest += """
    case "$pass" in
    1) reject_gen4m 13 ;;
    2)
""" + guest + """
        ;;
    3) reject_gen4m 116 ;;
    esac"""
p.write_text(init.replace("    reject_gen4m 95", guest if full else "    reject_gen4m 13"))
p = Path("expected.txt")
marker = "V265 conn_groups=2 wifi_groups=2 lock=1\nV19_VM_PHY=present_axi=unbound_wlan0=absent" if full else "V264 conn_groups=2 wifi_region=18 refused=1"
if axi:
    marker = marker.replace("V19_VM_PHY", "MIEL19 V267 second_wifi=denied stored=4\nV19_VM_PHY")
if verify:
    marker = marker.replace("V267 second_wifi=denied stored=4", "V268 checked=2 stored=4 reg=absent").replace("axi=unbound", "axi=bound")
if fixed:
    marker = marker.replace("axi=bound", "axi=unbound")
if early:
    marker = "V270 csr=missing before_emi=1\nMIEL19 V270 groups=0"
if profile:
    marker = "V275 exact=1 before_emi=1\nMIEL19 V275 groups=0"
    if sys.argv[1] == "278":
        marker = marker.replace("V275 exact", "V278 ready")
expected = p.read_text().replace("transport=none", "transport=ram264").replace(
    "Gen4m WMT_EMI27=-95 before_wiphy=1", marker)
if repeat:
    one, two = expected.removesuffix("V19_VM_DONE\n").split("V19_VM_PASS=2\n")
    fw = "MIEL19 Gen4m soc2_2 files=7 sha256=ok adie=unknown\n"
    expected = (one + fw + "MIEL19 Gen4m WMT_EMI27=-13 before_wiphy=1\n"
                + "V19_VM_PASS=2\n" + two + fw + "MIEL19 V266 checked=2 stored=4 rc=0\n"
                + "MIEL19 V266 checked=4 stored=4 rc=0\nV19_VM_PHY=present_axi=unbound_wlan0=absent\n"
                + "V19_VM_PASS=3\n" + two + fw + "MIEL19 V266 checked=2 stored=4 rc=0\n"
                + "MIEL19 V266 checked=3 stored=4 rc=-116\nV19_VM_DONE\n")
p.write_text(expected)
PY
if [[ "$mode" == 273 || "$mode" == 275 || "$mode" == 278 ]]; then source "$lab/guest273.sh"; fi
if [[ "$mode" == 312 || "$mode" == 316 || "$mode" == 317 || "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    echo "a253d0d761a2fa1437f9fe9d6f2b74454b807d9a645f839c90654f3278f7e509  $work/refs/xiaomi/drivers/memory/mediatek/emimpu.c" | sha256sum -c -
    sed -i '/groups264\[received264\] = \*tx;/i\    pr_info("EMI312 %08x %08x %08x\\n", tx->start, tx->end, tx->apc);' emi/miel-emi.c
fi
if [[ "$mode" == 313 || "$mode" == 314 || "$mode" == 315 || "$mode" == 316 || "$mode" == 317 || "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then python3 "$lab/fault313.py" "$kit"; fi
if [[ "$mode" == 314 || "$mode" == 315 ]]; then python3 "$lab/hold314.py"; fi
if [[ "$mode" == 315 ]]; then python3 "$lab/race315.py"; fi
if [[ "$mode" == 316 || "$mode" == 317 ]]; then python3 "$lab/read316.py" "$archive" "$lab"; fi
if [[ "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then source "$lab/build318.sh"; fi
make -s -C "$KDIR" M="$out/emi" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- KBUILD_EXTRA_SYMBOLS="$out/emi/wmt.symvers" W=1 KCFLAGS=-Werror modules
cp emi/miel-emi.ko stage/
if [[ "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    aarch64-linux-gnu-objdump -d stage/miel-emi.ko >virt318.dis
    if grep -Eq "\s(smc|hvc)\s|__arm_smccc_(smc|hvc)" virt318.dis; then exit 1; fi
fi
if [[ "$mode" == 269 || "$mode" == 270 || "$mode" == 275 || "$mode" == 278 ]]; then
    mkdir patched
    bash "$lab/build269.sh" "$work" "$out/patched" "$mode"
    cp patched/wlan_drv_gen4m.ko stage/
else
    cmp "$work/stage/wlan_drv_gen4m.ko" stage/wlan_drv_gen4m.ko
fi
(cd stage && sha256sum -- * > SHA256SUMS)
if [[ "$mode" == 312 || "$mode" == 317 ]]; then
    source "$lab/guest307.sh"
    source "$lab/guest311.sh"
    exit 0
fi
if [[ "$mode" == 313 || "$mode" == 314 || "$mode" == 315 || "$mode" == 316 || "$mode" == 318 || "$mode" == 319 || "$mode" == 320 || "$mode" == 321 || "$mode" == 322 || "$mode" == 323 || "$mode" == 324 || "$mode" == 325 || "$mode" == 326 || "$mode" == 327 || "$mode" == 328 || "$mode" == 329 || "$mode" == 330 || "$mode" == 331 || "$mode" == 332 || "$mode" == 333 || "$mode" == 334 || "$mode" == 335 || "$mode" == 336 || "$mode" == 337 || "$mode" == 338 || "$mode" == 339 || "$mode" == 340 || "$mode" == 341 || "$mode" == 342 || "$mode" == 343 ]]; then
    source "$lab/guest307.sh"
    bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
    passes=2
    if [[ "$mode" == 314 || "$mode" == 315 ]]; then passes=1; fi
    test "$(grep -cx "GEN4M_INIT errno=5" vm/summary.txt)" = "$passes"
    test "$(grep -cx "GEN4M_INIT errno=13" vm/summary.txt)" = 2
    test "$(grep -c "EMI313 exchange" vm/vm.log)" = "$((4 * passes))"
    if grep -Eq "Create wireless device success|initWlan::End" vm/vm.log; then exit 1; fi
    echo "V${mode}_OK"
    exit 0
fi
if [[ "$mode" == 307 ]]; then source "$lab/guest307.sh"; fi
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
errno=13
count=2
if [[ "$mode" == 266 ]]; then
    count=4
    grep -qx 'GEN4M_INIT errno=13' vm/summary.txt
    grep -qx 'GEN4M_INIT errno=116' vm/summary.txt
fi
if [[ "$mode" == 270 || "$mode" == 275 || "$mode" == 278 ]]; then
    errno=19
    if grep -Eq 'Create wireless device success|initWlan::End|V265 conn_groups|V268 checked' vm/vm.log; then exit 1; fi
elif [[ "$mode" != 264 && "$mode" != 273 && "$mode" != 307 ]]; then
    errno=0
    for marker in 'Create wireless device success' 'initWlan::End' 'exitWlan:(INIT INFO) exitWlan'; do
        test "$(grep -Fc "$marker" vm/vm.log)" = "$count"
    done
fi
test "$(grep -c "GEN4M_INIT errno=$errno$" vm/summary.txt)" = "$count"
if [[ "$mode" == 267 ]]; then
    grep -E "Create wireless device success|V267 second_wifi|CONNAC: probe|initWlan::End|GEN4M_INIT errno=0|V19_VM_PHY=" vm/vm.log |
        sed -E "s/^.*(Create wireless device success|V267 second_wifi|CONNAC: probe|initWlan::End)/\1/;s/\r$//" >vm/axi267.log
    cmp "$lab/checks/axi267.log" vm/axi267.log
fi
if [[ "$mode" == 268 ]]; then
    grep -E 'V268 checked|WIFI-OF:|mtk_axi_probe\(\) done|initWlan::End|GEN4M_INIT errno=0|V19_VM_PHY=' vm/vm.log |
        sed -E 's/^.*(V268 checked|WIFI-OF:|mtk_axi_probe\(\) done|initWlan::End)/\1/;s/\r$//' >vm/axi268.log
    cmp "$lab/checks/axi268.log" vm/axi268.log
fi
if [[ "$mode" == 269 ]]; then
    grep -E 'V268 checked|WIFI-OF:|V269 AXI|mtk_axi_probe\(\) done|initWlan::End|GEN4M_INIT errno=0|V19_VM_PHY=' vm/vm.log |
        sed -E 's/^.*(V268 checked|WIFI-OF:|V269 AXI|mtk_axi_probe\(\) done|initWlan::End)/\1/;s/\r$//' >vm/axi269.log
    cmp "$lab/checks/axi269.log" vm/axi269.log
fi
if [[ "$mode" == 273 ]]; then
    cmp "$lab/checks/emi273.log" vm/result
    if grep -Eq "Create wireless device success|initWlan::End|WARNING: CPU|Oops:|BUG:|Call trace:" vm/vm.log; then exit 1; fi
fi
if [[ "$mode" == 275 ]]; then source "$lab/short275.sh"; fi
if [[ "$mode" == 278 ]]; then source "$lab/edge278.sh"; fi
if [[ "$mode" == 307 ]]; then
    cmp "$lab/checks/boot307.log" vm/result
    if grep -Eq "Create wireless device success|initWlan::End" vm/vm.log; then exit 1; fi
fi
echo "V${mode}_OK"
