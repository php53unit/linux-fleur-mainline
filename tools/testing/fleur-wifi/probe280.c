// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/of.h>
#include <linux/mfd/mt6358/registers.h>
#include "miel-pwrap.h"

static DEFINE_MUTEX(wacs_lock);
static int req, status, scenario, reads;

static int check_pmic_locked(void)
{
	return 0;
}

static int read_many(const u16 *regs, u16 *v, size_t count)
{
	memset(v, 0, count * sizeof(*v));
	reads++;
	if (scenario == 3 && reads == 4)
		return -ETIMEDOUT;
	if (regs[0] == MT6358_LDO_VCN18_CON0) {
		v[0] = req;
		/* Внешний владелец меняет запрос после выборки RG.
		 * DA некоторое время сохраняет прежнее значение. */
		if (reads == 1 && scenario == 1)
			req = 0;
	} else if (regs[0] == MT6358_LDO_VCN18_CON1) {
		v[0] = status << 14;
		if (scenario == 2 && reads == 4)
			req = 0;
	} else {
		return -EINVAL;
	}
	return 0;
}

#include "snapshot280.inc"

static int sample280(void)
{
	struct miel_supply s;
	int rc = miel_pwrap_snapshot(&s);

	return rc ?: vcn_state(&s, V18);
}

static int __init probe280_init(void)
{
	int first, second, i;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	for (i = 0; i < 8; i++) {
		req = i >> 2;
		status = i & 3;
		if (sample280() != (!i ? 0 : i == 7 ? 1 : -EAGAIN))
			return -EINVAL;
	}
	for (scenario = 0; scenario < 4; scenario++) {
		req = 1;
		status = 3;
		reads = 0;
		first = sample280();
		second = sample280();
		pr_info("PROBE280 case=%d first=%d second=%d final_req=%d reads=%d\n",
			scenario, first, second, req, reads);
	}
	return -ENODEV;
}
module_init(probe280_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt VCN18 sampling check");
