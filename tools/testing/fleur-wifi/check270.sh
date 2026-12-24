#!/bin/bash
# Сопоставляем профиль платы и условия старого адаптера без загрузки образа.
set -euo pipefail
dtb="$1/slot-b-v65-wifi-boot/files/checked-merged.dtb"
client=/wifi@18000000
test "$(fdtget -t s "$dtb" "$client" compatible)" = mediatek,wifi
test "$(fdtget -t s "$dtb" "$client" status)" = disabled
test "$(fdtget -t x "$dtb" "$client" reg)" = '0 18000000 0 100000'
grep -Fq 'b = of_find_node_by_path("/wifi@18000000");' "$2/emi/miel-emi.c"
grep -Fq 'if (a && b && !of_device_is_available(a) && !of_device_is_available(b))' "$2/emi/miel-emi.c"
echo 'V270 dtb=disabled reg=present v19_requires_disabled=1'
