files="$archive/slot-b-v65-wifi-boot/files"
board="$files/checked-merged.dtb"
cp "$archive/slot-b-v56-wifi/sspm/route56.h" .
gzip -dc "$files/miel-v65-wifi.cpio.gz" | cpio --quiet -i --to-stdout miel-sspm-ctrl.ko >ctrl.ko
sha256sum -c - <<'SUMS'
109b7da1507775dd70dbaaa40c6933d441dc8fa14ad025b33489d98603bcadc8  ctrl.ko
6a61ee9f4c073866a308bea0bd9a34d4f9ebb40677f67c97d75dc887a0fa6baf  route56.h
SUMS
aarch64-linux-gnu-objdump -d --disassemble=startup ctrl.ko >startup.dis
grep -q 'bl.*<route56>' startup.dis
grep -q 'bl.*<evidence56>' startup.dis
route302() {
    local c=/miel-wifi-resources p=/sspm@10400000
    local ref idx
    read -r ref idx <<<"$(fdtget -tx "$board" "$c" mboxes)"
    test "$ref" = "$(fdtget -tx "$board" "$p" phandle)"
    test "$idx" = 2
    # Создаём только логическую связь. Ни reg, ни IRQ не копируем.
    fdtput -c virt.dtb "$c" "$p"
    for node in "$p" "$c"; do
        fdtput -ts virt.dtb "$node" status "$(fdtget -ts "$board" "$node" status)"
    done
    fdtput -ts virt.dtb "$p" compatible $(fdtget -ts "$board" "$p" compatible)
    fdtput -tx virt.dtb "$p" phandle "$ref"
    fdtput -tx virt.dtb "$p" '#mbox-cells' "$(fdtget -tx "$board" "$p" '#mbox-cells')"
    fdtput -ts virt.dtb "$c" mbox-names "$(fdtget -ts "$board" "$c" mbox-names)"
    fdtput -tx virt.dtb "$c" mboxes "$ref" "$idx"
}
