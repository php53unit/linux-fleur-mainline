// SPDX-License-Identifier: GPL-2.0
#define main test303
#include "init303.c"
#undef main

extern void publish304(void *, int);

int main(void)
{
	unsigned int published = 0, both = 0, zero = 0, failures = 0;

	if (getpid() != 1)
		return 1;
	for (unsigned int mask = 0; mask < 128; mask++) {
		int evidence;

		/* Каждый случай начинает с нового нулевого поля published.
		 * Номер меняется согласованно во всех трёх полях v303. */
		setup(mask & 16 ? 0 : 4);
		ctrl[2724] = !(mask & 2);
		ctrl[2725] = !(mask & 4);
		ctrl[2726] = !(mask & 8);
		ctrl[2690] = !!(mask & 32);
		ctrl[264] = !!(mask & 64);
		publish304(ctrl, mask & 1 ? -1 : 0);
		evidence = evidence56(ctrl);
		published += ctrl[2984];
		both += ctrl[2984] && evidence;
		failures += ctrl[2984] != (mask == 0);
		if (mask == 16)
			zero = evidence;
	}
	printf("PROBE304 cases=128 published=%u both=%u zero_evidence=%u mismatch=%u\n",
	       published, both, zero, failures);
	fflush(stdout);
	sleep(1);
	reboot(RB_POWER_OFF);
	return 1;
}
