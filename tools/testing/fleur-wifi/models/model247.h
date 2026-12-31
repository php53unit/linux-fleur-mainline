/* SPDX-License-Identifier: GPL-2.0-only */
#include "model247_gate.h"

static int run247(void)
{
	int i, j, bit;

	for (i = 0; i < ARRAY_SIZE(samples247); i++) {
		int rejected = 0, ignored = 0;

		for (j = 0; j < NREG77; j++) {
			for (bit = 0; bit < 16; bit++) {
				struct state77 s = samples247[i];

				s.word[j] ^= BIT(bit);
				if (masks247[j] & BIT(bit))
					rejected += !off77(&s);
				else
					ignored += off77(&s);
			}
		}
		/* Снимок не подтверждает владение или состояние защиты шины. */
		printk(KERN_INFO "V247_OFF %d %d %d %d\n", i, off77(&samples247[i]),
		       rejected, ignored);
	}
	return 0;
}
