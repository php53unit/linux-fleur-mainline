// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>

#include "miel-rr.h"

static ushort seed;
module_param(seed, ushort, 0400);
static bool recover;
module_param(recover, bool, 0400);

/* На Miel разрешена только одна контрольная метка в пустых полях №15. */
static int seed_empty(void)
{
	void __iomem *p = miel_rr_open();
	int ret = -EBUSY;
	u32 val;

	if (!p)
		return -ENODEV;
	if (miel_rr_read(p, &val) && !val) {
		ret = miel_rr_write(p, seed, false, 0, 0) ? 0 : -EIO;
		if (!ret)
			pr_info("miel-rr-seed: %04x verified\n", seed);
	}
	miel_rr_close(p);
	return ret;
}

static int test_virt(void __iomem *p)
{
	/* За пределами гостевых 1023 МиБ, сразу после ramoops. */
	const u32 header[16] = { 0x43474244, 64, 128, 16, 192, 256, 64,
				  [10] = 2048, [11] = 320 };
	u32 v, offset;
	int i;

	if (recover) {
		if (!miel_rr_layout(p) || !miel_rr_read(p, &v) ||
		    RR_TAG(v) != 0xb731 || !(v & RR_DEEP) ||
		    strcmp(miel_rr_steps[RR_STEP(v)], "psci_call") || (s8)v)
			return -EIO;
		pr_info("miel-rr-test: recovered psci_call\n");
		return 0;
	}
	memset_io(p, 0, MIEL_RR_SIZE);
	memcpy_toio(p, header, sizeof(header));
	if (!miel_rr_read(p, &v) || v)
		return -EIO;
	for (i = 0; i < ARRAY_SIZE(header); i++) {
		if ((i >= 7 && i <= 9) || i == 13 || i == 14)
			continue;
		writel(header[i] + 1, p + i * 4);
		if (miel_rr_write(p, 1, false, 0, 0))
			return -EIO;
		writel(header[i], p + i * 4);
	}
	if (miel_rr_write(p, 0, false, 0, 0) ||
	    miel_rr_write(p, 1, true, 31, 0) || !miel_rr_read(p, &v) || v)
		return -EIO;
	for (i = 0; i < ARRAY_SIZE(miel_rr_steps); i++) {
		if (!miel_rr_write(p, 42, i != 0, i, -95) ||
		    !miel_rr_read(p, &v) || RR_STEP(v) != i || RR_TAG(v) != 42 ||
		    !!(v & RR_DEEP) != !!i || (s8)v != -95)
			return -EIO;
	}
	writel(1, p + RR_CHECK);
	if (miel_rr_read(p, &v) || miel_rr_write(p, 1, false, 0, 0))
		return -EIO;
	writel(1, p + RR_SUSPEND);
	writel(~1U, p + RR_CHECK);
	if (miel_rr_read(p, &v))
		return -EIO;
	writel(0, p + RR_CHECK);
	writel(0, p + RR_SUSPEND);
	if (!miel_rr_write(p, 0xb731, true, 12, 0))
		return -EIO;
	for (offset = 0; offset < MIEL_RR_SIZE; offset += 4) {
		u32 expected = offset < sizeof(header) ? header[offset / 4] : 0;

		if (offset != RR_SUSPEND && offset != RR_CHECK &&
		    readl(p + offset) != expected)
			return -EIO;
	}
	pr_info("miel-rr-test: layout, torn, stages and bounds OK\n");
	return 0;
}

static int __init rr_test_init(void)
{
	void __iomem *p;
	int ret;

	if (seed && !recover && of_machine_is_compatible("xiaomi,miel"))
		return seed_empty();
	if (seed || !of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	p = ioremap(0x7ffe0000, MIEL_RR_SIZE);
	if (!p)
		return -ENXIO;
	ret = test_virt(p);
	iounmap(p);
	return ret;
}

static void __exit rr_test_exit(void) {}
module_init(rr_test_init);
module_exit(rr_test_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel v25 suspend record test");
