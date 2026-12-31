/* SPDX-License-Identifier: GPL-2.0-only */
#include "vibr-read.h"

static unsigned long long time_us(void)
{
	return ktime_get_ns() / 1000;
}

/* WACS2 не допускает запись, пока не закончен обмен. Никогда не
 * подтверждаем событие прерывания или потерянный ответ другой задачи. */
static int power(struct lens_io *io, bool on, bool *issued)
{
	u32 idle;
	int ret = io->view.valid(&io->view);

	static_assert(VCM_EN == 0x1d08);
	if (ret)
		return ret;
	if (on) {
		if (!issued || *issued)
			return -EALREADY;
		*issued = true;
	}
	writel(BIT(31) | ((u32)VCM_EN << 15) | (u32)on, io->base + 0xc20);
	return lens_wait(io, 0, &idle);
}

static int ocfb_write(struct lens_io *io, bool request)
{
	u32 idle;
	int ret = io->view.valid(&io->view);

	static_assert(MT6358_LDO_VIBR_CON2 == 0x1d18);
	if (ret)
		return ret;
	writel(BIT(31) | ((u32)MT6358_LDO_VIBR_CON2 << 15) |
	       (request ? BIT(9) : 0), io->base + 0xc20);
	return lens_wait(io, 0, &idle);
}

static int set_stbtd(struct lens_io *io, bool enable)
{
	u32 idle;
	int rc = io->view.valid(&io->view);

	static_assert(VCM_QI == 0x1d16);
	if (rc)
		return rc;
	writel(BIT(31) | ((u32)VCM_QI << 15) | (enable ? (3u << 9) : 0),
	       io->base + 0xc20);
	return lens_wait(io, 0, &idle);
}
