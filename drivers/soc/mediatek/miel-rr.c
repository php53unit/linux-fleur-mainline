// SPDX-License-Identifier: GPL-2.0-only
#include <linux/miel-pm-test.h>

#ifdef MIEL_PM_MARKERS
#include <linux/init.h>
#include <linux/random.h>

#include "miel-rr.h"

static void __iomem *miel_rr;
static u16 boot_tag;

static int __init miel_rr_init(void)
{
	void __iomem *p = miel_rr_open();
	u32 val;

	if (!p)
		return 0;
	if (!miel_rr_read(p, &val)) {
		pr_warn("miel-rr: unknown or torn record, disabled\n");
		miel_rr_close(p);
		return 0;
	}
	if (val)
		pr_info("miel-rr: prev=%04x step=%s deep=%d rc=%d\n",
			RR_TAG(val), miel_rr_steps[RR_STEP(val)], !!(val & RR_DEEP), (s8)val);
	boot_tag = get_random_u16();
	if (!boot_tag || boot_tag == RR_TAG(val))
		boot_tag = RR_TAG(val) == 1 ? 2 : 1;
	pr_info("miel-rr: boot=%04x wdt=%08x last=%08x\n",
		boot_tag, readl(p + 64), readl(p + 128));
	miel_rr = p;
	return 0;
}
late_initcall(miel_rr_init);

/* Только поток suspend под system_transition_mutex, без событий отдельных CPU. */
void miel_rr_mark(const char *step, bool deep, int rc)
{
	int i;

	if (!miel_rr)
		return;
	i = match_string(miel_rr_steps, ARRAY_SIZE(miel_rr_steps), step);
	if (i > 0 && !miel_rr_write(miel_rr, boot_tag, deep, i, rc))
		pr_warn_once("miel-rr: write failed\n");
}
#endif
