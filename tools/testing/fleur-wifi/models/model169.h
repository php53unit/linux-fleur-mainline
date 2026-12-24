static int run169(void)
{
	const u32 values[] = {0, 1, 2, 0x101};
	u32 i, j;

	for (i = 0; i < 64; i++) {
		u32 selector = (i >> 4) & 1, updates = 0;
		u32 gap, age = i & 32 ? 2000 : 750;

		/* Две уже разобранные записи. Прочие теги не меняют это поле. */
		for (j = 0; j < 2; j++) {
			u32 tag = i & BIT(j) ? 0x1d : 0x1a;

			if (tag == 0x1d) {
				selector = values[((i >> 2) + j) & 3];
				updates++;
			}
		}
		gap = selector == 1 ? 2000 : 750;
		printk(KERN_INFO "V169_LOAD %u %u %u %u %u\n", i, updates,
		       selector, gap, age >= gap);
	}
	return 0;
}
