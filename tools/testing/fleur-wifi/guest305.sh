# Проверяем связь исходников контроллера с локальным комплектом v65.
source "$lab/guest303.sh"
v65="$archive/slot-b-v65-wifi"
cmp ctrl.ko "$v65/build65/miel-sspm-ctrl.ko"
(cd "$v65" && sha256sum -c - <<'SUMS'
cb71237c0a17b4ed1261fddb3edd008c73fe491ca8107f084ac3f0e7cff01b87  sspm/authority.h
657dc794487f86349d60ce315c0eba999a2ed9cc46e47d7f6f5bf7812dbae03e  sspm/miel-sspm-ctrl.c
SUMS
)
aarch64-linux-gnu-nm -S ctrl.ko | grep -E '^0+ 0+150 t owner_check$'
cat >>local.S <<'ASM'
.text
.balign 16
.global check305
.type check305, %function
check305:
.incbin "text.bin", 0, 0x150
.size check305, .-check305
ASM
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -static -O2 "$lab/init305.c" local.S -o init
