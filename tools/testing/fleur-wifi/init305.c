// SPDX-License-Identifier: GPL-2.0
#define main test303
#include "init303.c"
#undef main

extern int check305(const void *);

int main(void)
{
	const unsigned int owner = 2552;
	unsigned char *o = ctrl + owner;

	if (getpid() != 1)
		return 1;
	/* Начальное состояние после devm_kzalloc. Далее добавляем
	 * только модельные наблюдения, без выдачи права на запись. */
	printf("PROBE305 zero=%d evidence=%d\n", check305(o), evidence56(ctrl));
	o[30] = o[31] = o[32] = o[33] = 1;
	printf("PROBE305 clocks=%d\n", check305(o));
	put(owner, 1);
	printf("PROBE305 unmatched=%d\n", check305(o));
	put(owner + 8, 1);
	put(owner + 16, 1);
	printf("PROBE305 no_power=%d\n", check305(o));
	o[24] = o[25] = o[26] = 1;
	printf("PROBE305 no_authority=%d evidence=%d\n", check305(o), evidence56(ctrl));
	fflush(stdout);
	sleep(1);
	reboot(RB_POWER_OFF);
	return 1;
}
