struct trace135 {
	u32 mask, busy, reads, delay, reset;
	bool idle;
};
struct ring135 { u32 u4RingSize, RxCpuIdx; };
struct desc135 { bool DMADONE; };
#include "extract135.h"

static int run135(void)
{
	u32 masks[] = {2, 8, 10};
	u32 i, j;

	for (i = 0; i < ARRAY_SIZE(masks); i++)
		for (j = 0; j <= 101; j++) {
			struct trace135 t = {.mask = masks[i], .busy = j};

			stop135(&t);
			printk(KERN_INFO "V135_IDLE %u %u %u %u %u %x\n",
			       t.mask, j, t.reads, t.delay, t.idle, t.reset);
		}

	for (i = 0; i < 8; i++)
		for (j = 0; j < 8; j++)
			printk(KERN_INFO "V135_CNT %u %u %u\n", i, j, count135(8, i, j));

	/* Независимо подставляем позднюю запись флага и изменение индекса DMA.
	 * Это проверка условий приёма, а не предположение о поведении контроллера.
	 */
	for (i = 0; i < 16; i++) {
		struct ring135 ring = {.u4RingSize = 8};
		struct desc135 desc = {.DMADONE = true};
		struct event134 old = {1, i & 4 ? 2 : 1, i & 8 ? 1 : 0};
		struct adapter134 adapter;
		bool copied, accepted;
		u8 seq;

		reset134(&adapter);
		seq = next134(&adapter);
		init135(&ring, &desc);
		if (i & 1)
			desc.DMADONE = true;
		copied = count135(8, ring.RxCpuIdx, !!(i & 2)) && desc.DMADONE;
		if (copied)
			consume135(&desc);
		accepted = copied && accept134(&old, seq);
		printk(KERN_INFO "V135_RX %u %u %u %u %u\n",
		       i, ring.RxCpuIdx, copied, accepted, desc.DMADONE);
	}
	return 0;
}
