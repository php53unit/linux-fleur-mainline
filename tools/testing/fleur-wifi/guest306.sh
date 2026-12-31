source "$lab/guest305.sh"
v72="$archive/slot-b-v72-wifi"
(cd "$v72" && sha256sum -c - <<'SUMS'
218c9f503b723f8a5156a089a9c4bc2d8aee4a520f429efc594f214413502d5c  build72/miel-sspm-ctrl.ko
c6761252553fd37952c0a46a9aef52abb43340385e8c4095511957a9bc958805  sspm/pmic72.h
8662896b29d02ca8bd0ac513a05887c69e9a0c7b5cff87c5192a64fb3666319c  sspm/miel-sspm-ctrl.c
SUMS
)
for f in authority.h miel-sspm-ctrl.c pmic72.h; do
    cmp "$v72/sspm/$f" "$archive/slot-b-v77-wifi/sspm/$f"
done
cmp "$v72/sspm/authority.h" "$v65/sspm/authority.h"
aarch64-linux-gnu-objcopy -O binary -j .text "$v72/build72/miel-sspm-ctrl.ko" t72
cmp -n 336 text.bin t72
sed -n '/^static const char \*channel72/,$p' "$v72/sspm/pmic72.h" >observe306.inc
aarch64-linux-gnu-gcc -I. -Wall -Wextra -Werror -static -O2 "$lab/init306.c" local.S -o init
