# Повторяем с теми же модулями, меняя только длину ресурса в гостевом DT.
mv vm vm-full
sed -i 's/reg 0 18000000 0 100000$/reg 0 18000000 0 1000/' run-vm.sh
sed -i 's/V275 exact=1/V275 exact=0/' expected.txt
bash run-vm.sh "$archive/slot-b-v18-wifi" "$out" "$KDIR/usr/gen_init_cpio"
test "$(grep -cx 'GEN4M_INIT errno=19' vm/summary.txt)" = 2
if grep -Eq 'Create wireless device success|initWlan::End|V265 conn_groups' vm/vm.log; then exit 1; fi
grep -h '^MIEL19 V275 ' vm-full/result vm/result >csr275.log
cmp "$lab/checks/csr275.log" csr275.log
