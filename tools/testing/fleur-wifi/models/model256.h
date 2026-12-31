/* SPDX-License-Identifier: GPL-2.0-only */
#include "model256_gate.h"

static int run256(void)
{
	int i;

	for (i = 0; i < 7; i++) {
		struct ram256 m = { .handed_off = true, .live.epoch = 1 };
		struct witness256 w = {
			.owners = ALL_BANKS, .private_clear = true,
			.empty_known = true, .paused = true, .reversible = true,
		};
		int rc;

		/* Раздельно моделируем наблюдаемую и скрытую блокировки. */
		if (i == 1)
			m.live.empty = BIT(WIFI);
		if (i >= 2)
			m.live.bank[WIFI] = policy256(0xbe000000ULL, 6 * SZ_1M);
		if (i == 3)
			m.live.bank[WIFI].apc[0] |= BIT(31);
		if (i == 4)
			m.live.locked = BIT(WIFI);
		if (i == 5)
			m.private_lock = true;
		if (i == 6)
			w.owners &= ~BIT(GPS);
		w.sample = m.live;
		rc = m.live.empty & BIT(WIFI) ? -EACCES : admit256(&m, i ? &w : NULL);
		printk(KERN_INFO "V256_EMI %d %d %d %d\n", i, rc, m.blocked, m.evidence);
	}
	return 0;
}
