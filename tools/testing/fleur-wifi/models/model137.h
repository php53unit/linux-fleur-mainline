struct block137 { u32 vir_base, size; };
struct trace137 {
	u32 delay, polls, off, removed, freed;
	u32 fault, region, domains, lock, applied, released;
	u64 start, end;
	bool probed;
	struct block137 blocks[3];
};

/* Здесь фиксируются запросы API, физические права памяти не меняются. */
#define DBGLOG(...) do {} while (0)
#define MTK_EMIMPU_NO_PROTECTION 0
#define MTK_EMIMPU_LOCK 1
#define mtk_emimpu_init_region(t, n) ((t)->region = (n), (t)->fault == 1)
#define mtk_emimpu_set_addr(t, a, b) do { (t)->start = (a); (t)->end = (b); } while (0)
#define mtk_emimpu_set_apc(t, d, p) do { if (!(p)) (t)->domains |= BIT(d); } while (0)
#define mtk_emimpu_lock_region(t, l) ((t)->lock = (l))
static int mtk_emimpu_set_protection(struct trace137 *t)
{
	t->applied = t->fault != 2;
	return t->applied ? 0 : -EIO;
}
#define mtk_emimpu_free_region(t) ((t)->released++)
#define KAL_DMA_FREE_COHERENT(dev, size, va, pa) (t->freed += (size))
#include "extract137.h"
#undef KAL_DMA_FREE_COHERENT
#undef mtk_emimpu_free_region
#undef mtk_emimpu_set_protection
#undef mtk_emimpu_lock_region
#undef mtk_emimpu_set_apc
#undef mtk_emimpu_set_addr
#undef mtk_emimpu_init_region
#undef MTK_EMIMPU_LOCK
#undef MTK_EMIMPU_NO_PROTECTION
#undef DBGLOG
#undef DOMAIN_AP
#undef DOMAIN_CONN
#undef HIF_SER_POWER_OFF_RETRY_COUNT
#undef HIF_SER_POWER_OFF_RETRY_TIME

static int run137(void)
{
	u32 i, f;

	for (i = 0; i <= 101; i++) {
		struct trace137 t = {};

		shutdown137(&t, i);
		printk(KERN_INFO "V137_SER %u %u %u %u\n", i, t.polls, t.delay, t.off);
	}
	for (i = 0; i < 3; i++)
		for (f = 0; f < 16; f++) {
			struct trace137 t = {.fault = i, .probed = !!(f & 1)};
			u32 j;

			/* Синтетическая база выше 4 ГиБ выявляет усечение адреса. */
			mpu137(&t, 0x100000000ULL, 0, 0x600000);
			for (j = 0; j < ARRAY_SIZE(t.blocks); j++) {
				t.blocks[j].vir_base = f & BIT(j + 1);
				t.blocks[j].size = BIT(j);
			}
			remove137(&t);
			printk(KERN_INFO "V137_WLAN %u %u %u %u %u %llx %llx %u %u %u %u %u\n",
			       i, f, t.removed, t.probed, t.freed, t.start, t.end,
			       t.region, t.domains, t.lock, t.applied, t.released);
			free137(&t);
			printk(KERN_INFO "V137_FREE %u %u %u\n", i, f, t.freed);
		}
	/* Две пары ячеек в одной области CONN. Старый DMA в модели
	 * сохраняет адреса первой пары независимо от выбора нового кольца.
	 */
	for (f = 0; f < 16; f++) {
		struct trace137 t = {};
		struct desc135 desc[2] = {};
		struct event134 events[2] = {};
		struct event134 *event = &events[!!(f & 1)];
		struct desc135 *rx = &desc[!!(f & 2)];
		struct buffer136 buf = {event, sizeof(*event)};
		bool accepted;

		mpu137(&t, 0x100000000ULL, 0, 0x600000);
		clear136(&buf);
		consume135(rx);
		if (t.applied && (t.domains & BIT(2))) {
			if (f & 4)
				events[0] = (struct event134){1, 1, 0};
			if (f & 8)
				desc[0].DMADONE = true;
		}
		/* Индекс DMA уже продвинулся, номер команды снова равен 1. */
		accepted = rx->DMADONE && accept134(event, 1);
		printk(KERN_INFO "V137_LATE %u %u %u %u\n", f, event->ucEID,
		       rx->DMADONE, accepted);
	}
	return 0;
}
