struct reg138 { u32 base, word; };
#define CONSYS_REG_READ(addr) (r->word)
#define CONSYS_SET_BIT(addr, mask) (r->word |= (mask))
#define CONSYS_CLR_BIT(addr, mask) (r->word &= ~(mask))
#include "extract138.h"
#undef CONSYS_SET_BIT
#undef CONSYS_CLR_BIT
#undef CONSYS_REG_READ
#undef CONSYS_HIF_PDMA_AXI_RREADY
#undef CONSYS_HIF_PDMA_AXI_RREADY_MASK

struct pair138 {
	struct event134 event;
	struct desc135 desc;
	u32 owner;
};

/* В стенде только независимое завершение именно этого поколения
 * разрешает вернуть обе ячейки. ACK защиты шины сюда не передаётся.
 */
static int reserve138(struct pair138 *pool, u32 generation, u32 completed)
{
	int i;

	for (i = 0; i < 2; i++)
		if (pool[i].owner == completed)
			pool[i].owner = 0;
	for (i = 0; i < 2; i++)
		if (!pool[i].owner) {
			pool[i] = (struct pair138){.owner = generation};
			return i;
		}
	return -EBUSY;
}

static int run138(void)
{
	u32 i, f;

	for (i = 0; i < 16; i++) {
		struct reg138 r = {i & 8 ? 1 : 0, (i & 3) | ((i & 4) << 14)};
		u32 enabled;

		rready138(&r, 1);
		enabled = r.word;
		rready138(&r, 0);
		printk(KERN_INFO "V138_BIT %u %x %x\n", i, enabled, r.word);
	}
	for (i = 0; i <= 7; i++) {
		int rc;

		/* Повторяем извлечённый путь MTCMOS из v127. */
		on127 = false;
		mode127 = i;
		ctrl127 = 13;
		trace127 = wait127 = ack127 = 0;
		rc = spm_mtcmos_ctrl_conn(0);
		if (bad127)
			return -EIO;
		printk(KERN_INFO "V138_BUS %u %d %u %x\n", i, rc, trace127, ack127);
	}
	for (i = 0; i < 4; i++)
		for (f = 0; f < 16; f++) {
			struct pair138 pool[2] = {};
			struct pair138 *old = &pool[0];
			int slot, next;
			bool naive, guarded;

			if (reserve138(pool, 1, 0) != 0 || reserve138(pool, 2, 0) != 1)
				return -EIO;
			/* 0 — нет завершения, 1/2 — подтверждённый владелец,
			 * 3 — постороннее подтверждение. Поздняя запись от 1
			 * возможна в модели лишь пока оно не завершено.
			 */
			slot = reserve138(pool, 3, i);
			if (i != 1 && (f & 1))
				old->event = (struct event134){1, 1, 0};
			if (i != 1 && (f & 2))
				old->desc.DMADONE = true;
			/* Для сравнения простое чередование выбирает ячейку 0. */
			naive = old->desc.DMADONE && accept134(&old->event, 1);
			guarded = slot >= 0 && pool[slot].desc.DMADONE &&
				  accept134(&pool[slot].event, 1);
			/* Повтор того же подтверждения не освобождает нового владельца. */
			next = reserve138(pool, 4, f >> 2);
			printk(KERN_INFO "V138_RX %u %u %d %u %u %d\n",
			       i, f, slot, naive, guarded, next);
		}
	return 0;
}
