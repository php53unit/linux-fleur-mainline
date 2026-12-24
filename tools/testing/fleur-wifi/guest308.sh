# Исходный комплект v19 остаётся на отдельном диске только для чтения.
source "$lab/guest307.sh"
cp "$kit/tests/ram.sha256" manifest308
truncate -s 96M kit308.ext4
mkfs.ext4 -q -d stage kit308.ext4
sha256sum kit308.ext4 >disk308.sha256
python3 - <<'PY'
from pathlib import Path

p = Path("run-vm.sh")
s = p.read_text()
i = s.index('for file in "$stage"')
j = s.index('"$cpio_tool" -t', i)
s = s[:i] + 'echo "file /manifest308 $root/manifest308 0400 0 0" >>extra.list\n' + s[j:]
s = s.replace("      -append ", """      -drive "file=$root/kit308.ext4,if=none,format=raw,readonly=on,id=kit308"
      -device virtio-blk-device,drive=kit308
      -append """)
p.write_text(s)
p = Path("vm-init")
# Штатная проверка SHA256SUMS выполняется сразу после копирования.
s = p.read_text().replace("cd /run/miel-v19", """cd /run/miel-v19
test -z "$(ls -A)"
test "$(cat /sys/block/vda/ro)" = 1
mkdir /kit308
mount -t ext4 -o ro,noload /dev/vda /kit308
cp /manifest308 SHA256SUMS
while read -r digest name; do
    cp "/kit308/$name" .
done <SHA256SUMS
umount /kit308
test "$(ls -1 *.ko | wc -l)" -eq 7""")
s = s.replace("test ! -d /sys/module/miel_wmt_memory", "echo V19_VM_DISK=readonly_files=14_unmounted=1\ntest ! -d /sys/module/miel_wmt_memory", 1)
p.write_text(s)
p = Path("expected.txt")
p.write_text("V19_VM_DISK=readonly_files=14_unmounted=1\n" + p.read_text())
PY
if [[ "$mode" == 311 ]]; then
    source "$lab/guest311.sh"
    return
fi
if [[ "$mode" == 310 ]]; then
    source "$lab/guest310.sh"
    return
fi
if [[ "$mode" == 309 ]]; then
    source "$lab/guest309.sh"
    return
fi
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
sha256sum -c disk308.sha256
test "$(grep -cx 'GEN4M_INIT errno=95' vm/summary.txt)" = 2
cmp vm/result "$lab/checks/disk308.log"
echo V308_OK
