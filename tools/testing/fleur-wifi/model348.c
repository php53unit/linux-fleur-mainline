// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/of.h>
#include "gps348.h"

/* Только QEMU. Успешное завершение требует обеих выборок. */
static int samples = -1;

int miel_gps_owner_v348(enum gps_op343 op, struct gps_sample343 *s)
{
	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	if (op == GPS_BEGIN343) {
		if (samples != -1)
			return -EBUSY;
		samples = 0;
		s->epoch = 348;
		return 0;
	}
	if (s->epoch != 348)
		return -ESTALE;
	if (op == GPS_SAMPLE343) {
		samples++;
		s->known = s->confirmed = GPS_ALL343;
		return 0;
	}
	if (op != GPS_END343 || samples != 2)
		return -EINVAL;
	samples = -1;
	pr_info("V348_OWNER_OK samples=2 end=1\n");
	return 0;
}
EXPORT_SYMBOL_GPL(miel_gps_owner_v348);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur QEMU-only GPS owner model");
