// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/of.h>
#include "gps348.h"

/* Только virt. Подтверждения домена и защиты шины не подменяют DMA. */
static const u32 missing[] = {
	GPS_TX_IDLE343 | GPS_RX_IDLE343 | GPS_DRAINED343,
	GPS_TX_IDLE343, GPS_RX_IDLE343, GPS_DRAINED343,
	GPS_QUEUE_EMPTY343, GPS_DRAINED343, 0,
};
static unsigned int scenario, samples;
static bool held;

int miel_gps_owner_v348(enum gps_op343 op, struct gps_sample343 *s)
{
	u32 mask;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    scenario >= ARRAY_SIZE(missing))
		return -ENODEV;
	if (op == GPS_BEGIN343) {
		if (held)
			return -EBUSY;
		held = true;
		samples = 0;
		s->epoch = scenario + 1;
		return 0;
	}
	if (!held || s->epoch != scenario + 1)
		return -ESTALE;
	if (op == GPS_SAMPLE343) {
		/* В шестом сеансе подтверждение теряется после чтения. */
		mask = scenario == 5 && !samples ? 0 : missing[scenario];
		s->known = s->confirmed = GPS_ALL343 & ~mask;
		samples++;
		return 0;
	}
	if (op != GPS_END343 || samples != (scenario < 5 ? 1 : 2))
		return -EINVAL;
	held = false;
	pr_info("V349_END case=%u samples=%u\n", ++scenario, samples);
	return 0;
}
EXPORT_SYMBOL_GPL(miel_gps_owner_v348);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur QEMU GPS DMA evidence tests");
