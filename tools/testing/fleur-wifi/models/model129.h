static u32 samples129[2], pos129, wp129, dev129, bt129, ar129, aw129, data129;
static bool vio129;
static u32 reads129;

static u32 status129(void)
{
	/* Флаг точки наблюдения и направление проверяются разными чтениями. */
	return samples129[pos129++ & 1];
}
#include "extract129.h"

static int run129(void)
{
	static const u32 flags[] = {0, 0x100, 0x200, 0x100000, 0x200000,
				    0x300300, 0x400, 0x800, ~0U};
	u32 write, i, variant, enabled;
	int rc;

	for (write = 0; write < 2; write++)
		for (i = 0; i < ARRAY_SIZE(flags); i++)
			for (variant = 0; variant < 4; variant++) {
				samples129[0] = flags[i];
				samples129[1] = variant & 1 ? 0 : flags[i];
				vio129 = variant & 2;
				pos129 = wp129 = dev129 = bt129 = 0;
				ar129 = aw129 = data129 = 0;
				/* У callback записи нет кода возврата. */
				if (write) {
					write_timeout_handler(NULL, NULL);
					rc = 0;
				} else {
					rc = read_timeout_handler(0x18007104, 0x10, NULL);
				}
				if (pos129 != 2 || bt129 != 1)
					return -EIO;
				printk(KERN_INFO "V129_ROW %u %u %u %d %u %u %u %u %u\n",
				       write, i, variant, rc, wp129, dev129, ar129, aw129, data129);
			}
	/* Одна и та же выборка с двумя настройками сборки gen4m. */
	for (enabled = 0; enabled < 2; enabled++)
		for (i = 0; i < 4; i++)
			for (variant = 0; variant < 3; variant++) {
				static const u32 words[] = {0, 0xdead0001, 0xdeadfeed, ~0U};
				u32 value = words[i];
				bool dead;

				reads129 = 0;
				dead = dead129(&value, enabled, variant != 0,
					       variant == 2 ? 0xdeadfeed : 0x6781);
				printk(KERN_INFO "V129_HIF %u %x %u %u %u\n",
				       enabled, value, variant, reads129, dead);
			}
	return 0;
}
