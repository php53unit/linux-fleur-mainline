# Оставляем SPI 285 и ту же сборку, меняем только тип сигнала.
mv vm vm-level
sed -i 's/interrupts 0 11d 4$/interrupts 0 11d 1/' run-vm.sh
sed -i 's/V278 ready=1/V278 ready=0/' expected.txt
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
test "$(grep -cx 'GEN4M_INIT errno=19' vm/summary.txt)" = 2
if grep -Eq 'Create wireless device success|initWlan::End|V265 conn_groups' vm/vm.log; then exit 1; fi
grep -hE '^MIEL19 (V278 ready|V275 groups)' vm-level/result vm/result >irq278.log
cmp "$lab/checks/irq278.log" irq278.log
