# Хеш всего модуля и отдельной evidence56 проверяются на этапе v303.
source "$lab/guest303.sh"
cat >>local.S <<'ASM'
.text
.balign 16
.global publish304
.type publish304, %function
publish304:
	stp x19, x30, [sp, #-16]!
	mov x19, x0
	mov w0, w1
	/* От возврата miel_sspm_check_v24 до общей точки выхода проверок. */
	.incbin "text.bin", 0x2140, 0x48
	ldp x19, x30, [sp], #16
	ret
.size publish304, .-publish304
ASM
aarch64-linux-gnu-gcc -Wall -Wextra -Werror -static -O2 "$lab/init304.c" local.S -o init
