# Изолированная функция без внешних переходов. Модуль в гостя не попадает.
source "$lab/guest302.sh"
aarch64-linux-gnu-objcopy -O binary -j .text ctrl.ko text.bin
dd if=text.bin of=evidence.bin bs=1 skip=608 count=192 status=none
echo 'b1567a915dd25a359efed4ff80c715d2ab08ed53575cb6c0011ae746fd8162b5  evidence.bin' | sha256sum -c -
cat >local.S <<'ASM'
.text
.balign 16
.global evidence56
.type evidence56, %function
evidence56:
.incbin "evidence.bin"
.size evidence56, .-evidence56
.section .note.GNU-stack,"",%progbits
ASM
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -static -O2 "$lab/init303.c" local.S -o init
