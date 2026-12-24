# Меняем только верхнюю границу динамического размещения в гостевом DT.
dtb="$archive/slot-b-v65-wifi-boot/files/checked-merged.dtb"
for tag in consys wifi; do
    node="/reserved-memory/$tag-reserve-memory"
    test "$(fdtget -tx "$dtb" "$node" alloc-ranges)" = '0 40000000 0 80000000'
    test "$(fdtget -tx "$dtb" "$node" alignment)" = '0 1000000'
done
sed -i '/^insmod \/miel-wmt-memory.ko/a cat /sys/module/miel_wmt_memory/parameters/regions' vm-init
cp expected.txt original311
for top in c b; do
    mkdir "case-$top"
    cp -r stage src lab vm-init run-vm.sh "case-$top/"
    ln Image307 ram307.gz "case-$top/"
    if [[ "$mode" == 311 ]]; then ln manifest308 kit308.ext4 "case-$top/"; fi
    (
        cd "case-$top"
        if [[ "$top" == b ]]; then
            sed -i '/^python3 vm-memory.py/a for tag in consys wifi; do fdtput -tx virt.dtb "/reserved-memory/$tag-reserve-memory" alloc-ranges 0 40000000 0 70000000; done' run-vm.sh
        fi
        conn=0x00000000be wifi=0x00000000bf
        if [[ "$top" == b ]]; then conn=0x00000000a0 wifi=0x00000000a1; fi
        sed "s/0x00000000be000000/${conn}000000/g" ../original311 >expected.txt
        bash run-vm.sh "$archive/slot-b-v18-wifi" "$PWD" "$KDIR/usr/gen_init_cpio"
        tr -d '\r' <vm/vm.log >serial311
        if [[ "$top" == b ]]; then grep -F "0x00000000a2000000..0x00000000b1ffffff (262144 KiB) map non-reusable mblock-21-md_mem_usage" serial311; fi
        grep -Fx "source=virt conn=${conn}000000 size=0x0000000000500000 wifi=${wifi}000000 size=0x0000000000600000 emi=unknown" serial311
        grep -F "${conn}000000..${conn}4fffff (5120 KiB) nomap non-reusable consys-reserve-memory" serial311
        grep -F "${wifi}000000..${wifi}5fffff (6144 KiB) nomap non-reusable wifi-reserve-memory" serial311
        if [[ "$mode" == 317 ]]; then
            test "$(grep -cx "GEN4M_INIT errno=5" vm/summary.txt)" = 2
            test "$(grep -cx "GEN4M_INIT errno=13" vm/summary.txt)" = 2
            exit 0
        fi
        if [[ "$mode" == 312 ]]; then
            python3 "$lab/decode312.py" serial311
            test "$(grep -cx 'GEN4M_INIT errno=0' vm/summary.txt)" = 2
            exit 0
        fi
        test "$(grep -cx 'GEN4M_INIT errno=95' vm/summary.txt)" = 2
    )
done
if [[ "$mode" == 311 ]]; then sha256sum -c disk308.sha256; fi
if [[ "$mode" == 317 ]]; then
    python3 "$lab/replay317.py" "$archive/slot-b-v18-wifi-emi-v3/tests/board.txt" case-{c,b}/serial311
fi
echo "V${mode}_OK"
