# Только для виртуальной машины. Исходный модуль остаётся в архиве.
mkdir wmt pwrap
cp "$v18/src/pwrap/"{miel-wmt,miel-pwrap}.h pwrap/
cp "$v18/src/wmt/miel-wmt-memory."{c,h} wmt/
echo '45f4ec2365307a72026d6f51687f6db02427b673cfb84eb0246e42922e5b7130  wmt/miel-wmt-memory.c' | sha256sum -c -
sed -i '
/if (vm ? strcmp/,/!of_machine_is_compatible("mediatek,mt6781"))/c\	if (!vm || strcmp(mode, "virt") || of_machine_is_compatible("xiaomi,miel") ||\n	    of_machine_is_compatible("mediatek,mt6781"))
s/ || of_device_is_available(client) ||/ ||\n	    (of_device_is_available(client) \&\&\n	     (strcmp(path, "\/wifi@18000000") || of_property_present(client, "reg") ||\n	      of_property_present(client, "interrupts") ||\n	      of_property_present(client, "interrupts-extended") ||\n	      of_property_present(client, "iommus") || of_property_present(client, "dmas"))) ||/
' wmt/miel-wmt-memory.c
# В v275 ресурс нужен только для сверки описания до безусловного отказа.
if [[ ${mode:-} == 275 || ${mode:-} == 278 ]]; then
    sed -i 's/of_property_present(client, "reg")/!of_property_present(client, "reg")/' wmt/miel-wmt-memory.c
fi
if [[ ${mode:-} == 278 ]]; then
    sed -i 's/of_property_present(client, "interrupts")/!of_property_present(client, "interrupts")/' wmt/miel-wmt-memory.c
fi
echo 'obj-m := miel-wmt-memory.o' >wmt/Makefile
make -s -C "$KDIR" M="$out/wmt" ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- W=1 KCFLAGS=-Werror modules
cp wmt/miel-wmt-memory.ko guest.ko
