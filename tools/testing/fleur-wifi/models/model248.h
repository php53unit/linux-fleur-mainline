/* SPDX-License-Identifier: GPL-2.0-only */
#include "model248_gate.h"

static int run248(void)
{
	static const u32 bits[] = { BIT(13), BIT(14), BIT(16), BIT(18) };
	int i, j;

	for (i = 0; i < 16; i++) {
		u32 ack = 0, unchanged = 0, start;

		for (j = 0; j < 4; j++)
			if (i & BIT(j))
				ack |= bits[j];
		start = ack;
		/* Идеализированная установка не даёт нового фронта при старой единице. */
		for (j = 0; j < ARRAY_SIZE(steps248); j++) {
			if (ack & steps248[j])
				unchanged |= BIT(j);
			ack |= steps248[j];
		}
		printk(KERN_INFO "V248_ACK %x %x %d %d %d\n", start, unchanged,
		       match248(start, false), match248(start, true), match248(ack, false));
	}
	return 0;
}
