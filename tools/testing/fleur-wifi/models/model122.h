static int run122(void)
{
	static const struct { u32 off, val, mask; } ops[] = {
#include "extract122.h"
	};
	static const u32 seeds[] = {0, ~0U, 0xa5a50055};
	static const u32 words[] = {0, ~0U, 0x80000001, 0xf0088000, 0x12345679};
	u32 k, i, sel, raw;

	reg121.mcu_conn_hif_on_base = 0x40000000;
	calls121 = reads121 = 0;
	for (k = 0; k < ARRAY_SIZE(seeds); k++) {
		sel = seeds[k];
		for (i = 0; i < ARRAY_SIZE(ops); i += 2) {
			if (ops[i].off != 0x14 || ops[i].mask != 0x7e ||
			    ops[i+1].off != 0x104 || ops[i+1].mask || ops[i+1].val)
				return -EIO;
			/* Селектор и ответ разделены, связь с адресом ROM неизвестна. */
			sel = (sel & ~ops[i].mask) | (ops[i].val & ops[i].mask);
			pc121 = words[(i / 2 + k) % ARRAY_SIZE(words)];
			raw = consys_read_cpupcr();
			printk(KERN_INFO "V122_ROW %u %u %08x 0x%08X\n", k, i/2, sel, raw);
		}
	}
	return calls121 || reads121 != 126 ? -EIO : 0;
}
