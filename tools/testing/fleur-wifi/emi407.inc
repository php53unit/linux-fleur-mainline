// SPDX-License-Identifier: GPL-2.0-only
#include "session407.h"
#include <linux/arm-smccc.h>
#include "transport406.inc"

static struct miel_bounds bounds;
static unsigned int groups407;
static bool lock407;
#ifdef VIRT407
static unsigned int fault407;
module_param(fault407, uint, 0000);
#endif
#ifdef MIEL408
#include "smc408.inc"
#elif !defined(VIRT407)
/* Читаем только зафиксированные смещения, с независимым контролем
 * региона 31. Сравнение APC не раскрывает отдельный флаг lock в ATF. */
static int profile407(unsigned int id, const struct reserved_mem *pool)
{
	u32 expected[] = { (pool->base - SZ_1G) >> 16,
		(pool->base + pool->size - 1 - SZ_1G) >> 16, 0xb6da28, 0xb6db6d };
	unsigned int pass, i;
	struct arm_smccc_res res;

	if (arm_smccc_1_1_get_conduit() != SMCCC_CONDUIT_SMC ||
	    (id != 18 && id != 27))
		return -ENODEV;
	for (pass = 0; pass < 2; pass++) {
		for (i = 0; i < 4; i++) {
			u32 off = (i + 1) * 0x100;

			arm_smccc_smc(0xc2000261, off + 31 * 4, 0, 0, 0, 0, 0, 0, &res);
			if (res.a0 != (i == 1 ? 0x3ffff : 0))
				return -EIO;
			arm_smccc_smc(0xc2000261, off + id * 4, 0, 0, 0, 0, 0, 0, &res);
			if (res.a0 != expected[i])
				return -EACCES;
		}
	}
	return 0;
}
#endif

static int exchange407(struct miel_transport *bus, const struct miel_packet *tx,
		       struct miel_packet *rx)
{
	unsigned int g = 1 - groups407 % 2, id = groups407 < 2 ? 27 : 18;
	const struct reserved_mem *pool = id == 27 ? bounds.conn : bounds.wifi;
	u32 apc = g ? 0xb6db6d : 0xb6da28;
	struct miel_wmt_regions pools;
	int ret;

	if (groups407 >= 6 || binding406_task != current || binding406_transport != bus)
		return -EPERM;
	ret = miel_stage_pools(&pools);
	if (ret)
		return ret;
	if (id == 18 && !g)
		apc |= BIT(31);
	if (tx->start != (id << 24 | pool->base >> 16) ||
	    tx->end != (g << 24 | (pool->base + pool->size - 1) >> 16) ||
	    tx->apc != apc)
		return -ERANGE;
#ifdef MIEL408
	ret = transfer408(tx);
	if (ret)
		return ret;
#elif defined(VIRT407)
	if (fault407 == 1 && id == 27)
		return -EACCES;
	if (id == 18 && !g && groups407 == 3)
		lock407 = fault407 != 2;
	if (groups407 == 4 && fault407 == 3)
		return -ESTALE;
#else
	ret = profile407(id, pool);
	if (ret)
		return ret;
#endif
	if (id == 18 && !g && !lock407)
		return -ENODATA;
	*rx = *tx;
	groups407++;
	return 0;
}

int miel_emi_check407(void)
{
	struct miel_wmt_regions pools;
	int ret;

	if (READ_ONCE(binding406_task) != current || !binding406_transport ||
	    binding406_transport->failed || !binding406_transport->locked ||
	    groups407 != 6 || !lock407)
		return -ENODATA;
	ret = miel_stage_pools(&pools);
#ifdef MIEL408
	if (!ret)
		ret = error408 ?: snapshot408();
#elif !defined(VIRT407)
	if (!ret)
		ret = profile407(27, bounds.conn);
	if (!ret)
		ret = profile407(18, bounds.wifi);
#endif
	return ret;
}
EXPORT_SYMBOL_GPL(miel_emi_check407);

static int submit407(const struct emimpu_region_t *r)
{
	struct miel_transport reader = { .exchange = exchange407 };
	struct miel_transport *orig;
	int ret;

	if (READ_ONCE(binding406_task) != current)
		return -EACCES;
	if (groups407 != 4)
		return submit406(&bounds, r);
	/* Оригинальный транспорт уже закрыт после заявки lock. Для повтора
	 * проверяем оба слова заново, не снимая блокировку и не выполняя SET. */
	orig = binding406_transport;
	if (!orig->locked || orig->failed || !r || r->rg_num != 18)
		return -EPERM;
	binding406_transport = &reader;
	ret = submit406(&bounds, r);
	binding406_transport = orig;
	if (ret)
		orig->failed = true;
	return ret;
}

static int start407_bound(void *arg)
{
	struct start407 *s = arg;
	int ret;

	s->stage = "init";
	ret = s->init();
#ifdef MIEL408
	if (error408) {
		s->stage = groups407 >= 4 ? "axi" : groups407 >= 2 ? "emi18" : "emi27";
		return error408;
	}
#endif
	if (ret || groups407 != 6) {
		s->stage = groups407 >= 4 ? "axi" :
			groups407 >= 2 ? "emi18" : ret == -EACCES ? "emi27" : "init";
		return ret ?: -ENODEV;
	}
	ret = miel_emi_check407();
	if (ret)
		return ret;
	s->stage = "conn";
	return s->capture(s->ctx);
}

int miel_emi_boot407(struct start407 *s)
{
	struct miel_transport transport = { .exchange = exchange407 };
	const char *args;
	int len = 0;

	if (!s || !s->init || !s->capture || !of_chosen)
		return -EINVAL;
	args = of_get_property(of_chosen, "bootargs", &len);
	if (!slot_b(args, len))
		return -EPERM;
#ifdef VIRT407
	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
#else
	if (of_machine_is_compatible("linux,dummy-virt") ||
	    !of_machine_is_compatible("mediatek,mt6781") ||
	    !of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
#endif
#ifdef MIEL408
	{
		int ret = miel_emi_run406(&transport, start407_bound, s);

		/* При неопределённом исходе SET откат небезопасен. Запрет
		 * повторной выдачи устанавливается до выхода из сеанса. */
		if (attempts408 && miel_wmt_memory_block406())
			return -EUCLEAN;
		return ret;
	}
#else
	return miel_emi_run406(&transport, start407_bound, s);
#endif
}
EXPORT_SYMBOL_GPL(miel_emi_boot407);
