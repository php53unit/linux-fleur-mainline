/* SPDX-License-Identifier: GPL-2.0 */
struct miel_wmt_regions { u64 conn, conn_size, wifi, wifi_size; };
static int mode255, trace255;

static int miel_stage_pools(struct miel_wmt_regions *p)
{
	*p = (struct miel_wmt_regions){ 1, 2, 3, 4 };
	trace255 = 1;
	return mode255 == 0 ? -ENODEV : 0;
}

static int miel_check_ram_fw(void)
{
	trace255 = trace255 * 10 + 2;
	return mode255 == 2 ? -ENOENT : 0;
}

static int miel_wmt_require_emi(void)
{
	trace255 = trace255 * 10 + 3;
	return mode255 == 3 ? -EOPNOTSUPP : 0;
}

static int kalSetDrvEmiMpuProtection(u64 base, int offset, u64 size)
{
	trace255 = trace255 * 10 + 4;
	if (base != 3 || offset || size != 4)
		return -EINVAL;
	return mode255 == 4 ? -EACCES : 0;
}

static int before255(void)
{
	u64 gConEmiPhyBaseFinal = mode255 == 1 ? 0 : 1, gConEmiSizeFinal = 2;
	int ret;

#include "model255_gate.h"
	/* Здесь заканчивается проверяемая вставка. Регистрации wiphy нет. */
	return 0;
}

static int run255(void)
{
	for (mode255 = 0; mode255 < 6; mode255++) {
		int rc = before255();

		printk(KERN_INFO "V255_PATH %d %d %d\n", mode255, rc, trace255);
	}
	return 0;
}
