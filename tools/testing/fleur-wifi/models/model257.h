/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/of_reserved_mem.h>

#define MTK_EMIMPU_NO_PROTECTION 0
#define MTK_EMIMPU_FORBIDDEN 5
struct emimpu_region_t {
	u64 start, end;
	unsigned int rg_num, *apc;
	bool lock;
};

static int miel_emi_check(const struct reserved_mem *conn, const struct reserved_mem *wifi)
{
	return conn && wifi && conn->size == 5 * SZ_1M && wifi->size == 6 * SZ_1M ? 0 : -EINVAL;
}

#include "model257_gate.h"

static int packets257;
static bool locked257;

static int exchange257(struct miel_transport *bus, const struct miel_packet *tx,
		       struct miel_packet *rx)
{
	packets257++;
	/* Модель хранит состояние отдельно от экземпляра транспорта. */
	if (locked257)
		return -EPERM;
	locked257 = !!(tx->apc & BIT(31));
	*rx = *tx;
	return 0;
}

static int run257(void)
{
	const struct reserved_mem conn = { .base = 0xbf000000, .size = 5 * SZ_1M };
	const struct reserved_mem wifi = { .base = 0xbe000000, .size = 6 * SZ_1M };
	const struct miel_bounds pools = { &conn, &wifi };
	unsigned int apc[MIEL_DOMAINS];
	struct emimpu_region_t r = {
		.start = wifi.base, .end = wifi.base + wifi.size - 1,
		.rg_num = 18, .apc = apc, .lock = true,
	};
	int i;

	for (i = 0; i < MIEL_DOMAINS; i++)
		apc[i] = i == 0 || i == 2 ? 0 : 5;
	for (i = 0; i < 3; i++) {
		struct miel_transport bus = { .exchange = exchange257 };
		struct miel_transport other = { .exchange = exchange257 };
		int first, second;

		packets257 = 0;
		locked257 = false;
		first = miel_submit(&pools, &r, &bus);
		if (i == 2)
			r.end--;
		second = miel_submit(&pools, &r, i == 0 ? &bus : &other);
		printk(KERN_INFO "V257_LOCK %d %d %d %d %d %d\n",
		       i, first, second, packets257, bus.locked, other.failed);
	}
	return 0;
}
