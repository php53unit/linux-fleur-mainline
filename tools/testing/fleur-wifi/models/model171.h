struct rx171 {
	u32 irq, u4NoMoreRfb, changes, trace;
};

static void receive171(struct rx171 *rx, u32 ring, bool data)
{
	rx->trace = rx->trace * 10 + (ring == 1 && !data ? 1 : !ring && data ? 2 : 9);
	if (ring == 1) {
		/* Синтетическое изменение источников между двумя проверками. */
		rx->u4NoMoreRfb ^= rx->changes & 1;
		rx->irq ^= (rx->changes >> 1) & 1;
	}
}

#include "extract171.h"

static int run171(void)
{
	u32 i;

	for (i = 0; i < 64; i++) {
		struct rx171 rx = {
			.irq = i & 3,
			.u4NoMoreRfb = (i >> 2) & 3,
			.changes = i >> 4,
		};

		dispatch171(&rx);
		printk(KERN_INFO "V171_RX %u %u %u %u\n", i, rx.trace, rx.irq, rx.u4NoMoreRfb);
	}
	return 0;
}
