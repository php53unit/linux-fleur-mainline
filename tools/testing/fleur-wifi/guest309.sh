# Проверяем разрешение зависимости WMT без тестового поставщика символа.
sed -i '/^file \/vm-pmic.ko /d' run-vm.sh
python3 - <<'PY'
from pathlib import Path
p = Path("vm-init")
s = p.read_text().split("insmod /vm-pmic.ko")[0]
p.write_text(s + """test ! -e /vm-pmic.ko
test -f /miel-pwrap.ko
if insmod /miel-pwrap.ko; then exit 1; fi
test ! -d /sys/module/miel_pwrap
echo V19_VM_PWRAP=unloaded
for mod in miel-emi miel-diag wmt_build_in_adapter btif; do
    insmod "./$mod.ko"
done
if insmod ./wmt_drv.ko; then exit 1; fi
test ! -d /sys/module/wmt_drv
test -z "$(ls /sys/class/ieee80211)"
for mod in btif wmt_build_in_adapter miel_diag miel_emi miel_wmt_memory; do
    rmmod "$mod"
done
echo V19_VM_DONE
trap - EXIT
busybox poweroff -f
""")
# Разрешаем только повторяющиеся сообщения об одном символе.
p = Path("run-vm.sh")
s = p.read_text().replace("if grep -E 'V19_VM_ABORT", """if grep "Unknown symbol" vm.log | grep -Fv "wmt_drv: Unknown symbol miel_pwrap_radio (err -2)"; then exit 1; fi
grep -Fq 'wmt_drv: Unknown symbol miel_pwrap_radio (err -2)' vm.log
grep -Fq "'/miel-pwrap.ko': No such device" vm.log
if grep -E 'V19_VM_ABORT""").replace("UNEXPECTED_PMIC|Unknown symbol|", "UNEXPECTED_PMIC|")
p.write_text(s)
PY
cp "$lab/checks/pwrap${mode}.log" expected.txt
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
sha256sum -c disk308.sha256
echo "V${mode}_OK"
