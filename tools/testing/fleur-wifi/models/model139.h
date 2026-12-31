struct pool139 {
	u32 pucRsvMemBase, pucRsvMemVirBase, u4Offset, limit;
};
struct span139 { u32 pa, va; };
#include "extract139.h"

/* Размеры и число элементов из mtk_axi_probe в проверенном ELF Xiaomi.
 * Для MSDU передаём размер до выравнивания, как в штатном вызове.
 */
static const struct { u32 count, bytes; } layout139[] = {
	{4, 8192}, {1, 8192}, {1, 256}, {512, 4096},
	{512, 2352}, {16, 3840}, {1536, 0x61c + 32},
};

static bool group139(struct pool139 *p, u32 idx)
{
	u32 j;

	for (j = 0; j < layout139[idx].count; j++) {
		struct span139 span;
		u32 start = p->u4Offset;

		if (!alloc139(p, layout139[idx].bytes, &span) ||
		    span.pa != start || span.va != start + 1 ||
		    p->u4Offset <= start || p->u4Offset > p->limit)
			return false;
	}
	return true;
}

static bool generation139(struct pool139 *p, bool full)
{
	/* Не публикуем частично выделенное поколение при нехватке места. */
	struct pool139 trial = *p;

	if ((full && !group139(&trial, 1)) || !group139(&trial, 2) ||
	    (full && !group139(&trial, 4)) || !group139(&trial, 5))
		return false;
	*p = trial;
	return true;
}

static int run139(void)
{
	struct pool139 base = {.pucRsvMemVirBase = 1, .limit = 0x600000};
	u32 i, j;

	for (i = 0; i < ARRAY_SIZE(layout139); i++) {
		u32 start = base.u4Offset;

		if (!group139(&base, i))
			return -EIO;
		printk(KERN_INFO "V139_MAP %u %x %x\n", i, start, base.u4Offset);
	}
	for (i = 0; i < 2; i++) {
		struct pool139 pool = base;
		u32 bytes = i ? 1274112 : 61696;

		for (j = 1; j <= 8; j++) {
			bool ok = generation139(&pool, i);

			printk(KERN_INFO "V139_GEN %u %u %u %x\n", i, j, ok, pool.u4Offset);
		}
		/* Штатная проверка отклоняет даже точное равенство границе. */
		for (j = 0; j <= 16; j++) {
			struct pool139 test = base;
			bool ok;

			test.limit = test.u4Offset + bytes + j - 8;
			ok = generation139(&test, i);
			printk(KERN_INFO "V139_BOUND %u %u %u %x\n", i, j, ok, test.u4Offset);
		}
	}
	/* Драйвер продолжает смещения от первой базы. Проверяем смежность
	 * двух выделений отдельно в DMA-адресах и в отображении CPU.
	 */
	for (i = 0; i < 4; i++) {
		struct pool139 trial = base;
		u32 second_pa = 0x400000 + (i & 1 ? 4096 : 0);
		u32 second_va = 0x400001 + (i & 2 ? 4096 : 0);
		bool adjacent = second_pa == base.pucRsvMemBase + 0x400000 &&
				second_va == base.pucRsvMemVirBase + 0x400000;
		bool ok = adjacent && generation139(&trial, false);

		printk(KERN_INFO "V139_SPLIT %u %u %x\n", i, ok, trial.u4Offset);
	}
	return 0;
}
