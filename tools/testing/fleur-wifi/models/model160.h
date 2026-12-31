#include "extract160.h"

static int run160(void)
{
	u32 i;

	printk(KERN_INFO "V160_CTRL %x\n", 0x10001000 + LB160_BUS_INFRA_CTRL);
	for (i = 0; i < LB160_NUM_INFRASYS_MON; i++)
		printk(KERN_INFO "V160_WORD %u %x\n", i,
		       0x10001000 + LB160_BUS_INFRA_SNAPSHOT + 4 * i);

	for (i = 0; i < 256; i++) {
		bool combined = i & 4, missing = i & 8, race = i & 16;
		bool aw = i & 32, conn = i & 64;
		u32 ctrl = (i & 1) | (i & 128 ? 0xffff0000 : 0);
		u32 peri = (i >> 1) & 1;
		u32 words = 0;
		int evidence = -EAGAIN;

		/* Только наблюдение в модели. При смене статуса между
		 * чтениями не связываем снимок с первоначальным событием.
		 */
		if (!missing) {
			u32 after = race ? ctrl ^ 1 : ctrl;

			if (dump160(ctrl, peri, combined))
				words = LB160_NUM_INFRASYS_MON;
			if (after == ctrl)
				evidence = ctrl & 1;
		}
		/* Источник запроса скрыт от LastBus. Метка нужна для парных тестов. */
		printk(KERN_INFO "V160_BUS %u %u %d %u %u\n",
		       i, words, evidence, aw, conn);
	}
	return 0;
}
