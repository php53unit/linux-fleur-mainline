static struct { u32 ap_rgu_base, mcu_base; } reg120;
static u32 loss120, writes120, bit120, trace120, n120, delay120;
static bool bad120;

static void write120(u32 addr, u32 val, u32 mask)
{
	if (addr != 0x3018 || mask != 0xff001000 ||
	    val != (writes120 ? 0x88000000 : 0x88001000))
		bad120 = true;
	/* Потерю записи вводим после проверки запроса драйвера. */
	if (!(loss120 & BIT(writes120)))
		bit120 = !!(val & BIT(12));
	writes120++;
}

static u32 read120(u32 addr)
{
	if (addr != 0x2600)
		bad120 = true;
	n120++;
	switch (trace120) {
	case 0: case 1: return 0x1d1e;
	case 2: case 3: return n120 == 1 ? 0 : 0x1d1e;
	case 4: return n120 == 1 ? ~0U : 0x1d1e;
	case 5: return n120 == 42 ? 0x1d1e : 0;
	case 6: return n120 == 43 ? 0x1d1e : 0;
	default: return ~0U;
	}
}
#include "extract120.h"

static int run120(void)
{
	u32 mode, held, id;
	bool ok;

	for (mode = 0; mode < 5; mode++)
		for (trace120 = 0; trace120 < 8; trace120++) {
			reg120.ap_rgu_base = mode == 4 ? 0 : 0x3000;
			reg120.mcu_base = 0x2000;
			loss120 = mode;
			writes120 = bit120 = n120 = delay120 = id = 0;
			bad120 = false;
			consys_hw_reset_bit_set_120(1);
			held = bit120;
			consys_hw_reset_bit_set_120(0);
			/* Источник ответа независим от состояния модели RGU. */
			ok = !consys_polling_goto_idle_120(&id);
			if (bad120)
				return -EIO;
			printk(KERN_INFO "V120_ROW %u %u %u %u %u %u %u %u %x\n",
				mode, trace120, writes120, held, bit120, ok, n120, delay120, id);
		}
	return 0;
}
