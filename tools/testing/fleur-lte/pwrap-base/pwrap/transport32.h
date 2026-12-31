/* SPDX-License-Identifier: GPL-2.0-only */
/* Одинаковый код regmap на стенде и у владельца PWRAP. */
struct rail32 {
	struct cs_io *io;
	bool turning_on, held, failed;
	u16 saved;
	u64 epoch;
	int (*profile)(struct cs_io *);
};
static int reg_read32(void *ctx, unsigned int reg, unsigned int *out)
{
	struct rail32 *n = ctx;
	int ret;

	lockdep_assert_held(&wacs_lock);
	if (reg != MT6358_LDO_VCN18_CON0 && reg != MT6358_LDO_VCN18_CON1)
		return -EPERM;
	ret = cs_permit(n->io);
	if (!ret)
		ret = wacs_fetch(reg, out);
	return ret ?: cs_permit(n->io);
}

static int reg_write32(void *ctx, unsigned int reg, unsigned int val)
{
	struct rail32 *n = ctx;
	unsigned int old;
	u32 idle;
	ktime_t deadline;

	/* Проверяем только переход EN. Нет пути записи произвольной маски. */
	lockdep_assert_held(&wacs_lock);
	if (reg != MT6358_LDO_VCN18_CON0 || val > U16_MAX ||
	    (n->profile && (n->failed || n->epoch != n->io->generation ||
			    n->profile(n->io) || val != (n->saved | n->turning_on))) ||
	    reg_read32(n, reg, &old) || (old & 3) != !n->turning_on ||
	    val != (old ^ 1) || wacs_ready() || cs_permit(n->io))
		return -EACCES;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((reg >> 1) << 16) | val, WACS2_CMD);
	if (wacs_wait_fresh(0, &idle, deadline)) {
		wacs_uncertain = true;
		return -EUCLEAN;
	}
	return cs_permit(n->io);
}

#include "transition40.h"

static const struct regmap_config map32 = {
	.reg_bits = 16, .reg_stride = 2, .val_bits = 16, .cache_type = REGCACHE_NONE,
	.reg_read = reg_read32, .reg_write = reg_write32,
};

