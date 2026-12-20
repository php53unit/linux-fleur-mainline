# Сборка WMT отдельно, чтобы заголовки v18 не заменили заголовки EMI v19.
(
    mkdir provider
    cd provider
    out=$PWD
    v18="$archive/slot-b-v18-wifi"
    source "$lab/guest272.sh"
)
cp provider/guest.ko stage/miel-wmt-memory.ko
sed -i 's|insmod /miel-wmt-memory.ko|insmod ./miel-wmt-memory.ko|' vm-init
sed -i '/^python3 vm-memory.py virt.dtb$/a fdtput -t s virt.dtb /wifi@18000000 status okay' run-vm.sh
# WMT уже проверил оба пула. Повторно исключаем ресурсы у клиента EMI.
sed -i '
s/a \&\& b \&\& !of_device_is_available(a) \&\& !of_device_is_available(b)/vm \&\& a \&\& b \&\& !of_device_is_available(a) \&\& of_device_is_available(b) \&\&\n	    of_device_is_compatible(b, "mediatek,wifi") \&\& !of_property_present(b, "reg") \&\&\n	    !of_property_present(b, "interrupts") \&\& !of_property_present(b, "interrupts-extended") \&\&\n	    !of_property_present(b, "dmas") \&\& !of_property_present(b, "iommus")/
s/clients=disabled/clients=wifi-only/
' emi/miel-emi.c
sed -i 's/clients=disabled/clients=wifi-only/' expected.txt
if [[ "$mode" == 275 || "$mode" == 278 ]]; then
    sed -i 's/!of_property_present(b, "reg")/of_property_present(b, "reg")/' emi/miel-emi.c
    sed -i '/^fdtput .*status okay/a fdtput -t x virt.dtb /wifi@18000000 reg 0 18000000 0 100000' run-vm.sh
fi
if [[ "$mode" == 278 ]]; then
    test "$(fdtget -tx "$archive/slot-b-v65-wifi-boot/files/checked-merged.dtb" /wifi@18000000 interrupts)" = "0 11d 4"
    sed -i 's/!of_property_present(b, "interrupts")/of_property_present(b, "interrupts")/' emi/miel-emi.c
    sed -i '/^fdtput .*status okay/a fdtput -t x virt.dtb /wifi@18000000 interrupts 0 11d 4' run-vm.sh
fi
