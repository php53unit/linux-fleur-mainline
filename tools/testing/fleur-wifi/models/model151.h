struct id151 { u32 mask, value; bool conn; };
#include "extract151.h"

static bool conn151(const struct id151 *table, u32 count, u32 id)
{
	bool conn = false;
	u32 j;

	for (j = 0; j < count; j++)
		if ((id & table[j].mask) == table[j].value)
			conn = table[j].conn;
	return conn;
}

static int run151(void)
{
	u32 i;

	for (i = 0; i < 65536; i++) {
		if (i < 16384 && conn151(top151, ARRAY_SIZE(top151), i))
			printk(KERN_INFO "V151_TOP %x\n", i);
		if (conn151(emi151, ARRAY_SIZE(emi151), i))
			printk(KERN_INFO "V151_EMI %x\n", i);
	}
	for (i = 0; i < 64; i++) {
		bool frozen = i & 1, covered = i & 2, mapped = i & 4;
		bool pending = i & 8, valid = i & 16, fresh = i & 32;
		/* Условный мост к EMI: соответствие ID и полнота наблюдения
		 * на устройстве неизвестны. Пустой снимок не заменяет их.
		 */
		u32 aw = pending && valid ? BIT(22) | (4 << 8) : 0;
		u32 axi = (aw >> 8) & 0x1fff;
		bool seen = mapped && (aw & BIT(22)) &&
			conn151(emi151, ARRAY_SIZE(emi151), (axi << 3) | 4);
		bool allow = frozen && covered && mapped && valid && fresh && !seen;

		printk(KERN_INFO "V151_AW %u %u %u\n", i, seen, allow);
	}
	return 0;
}
