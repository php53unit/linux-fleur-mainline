static int run168(void)
{
	const u32 elapsed[] = {0, 749, 750, 751, 1999, 2000, 2001, 0x800007d0};
	u32 i;

	for (i = 0; i < 128; i++) {
		u32 gap = i & 8 ? 2000 : 750;
		u32 last = 0xffffff00, start = last + elapsed[i & 7];
		u32 failed = i & 16 ? 0 : 3, logged = 2, emit = 0;

		if (i & 64) {
			/* Уже полученное владение обходит обнуление обоих полей. */
		} else if (i & 32) {
			failed = logged = 0;
		} else {
			/* B.MI проверяет бит знака разности, а не условие LT. */
			if (!failed || !((start - gap - last) & BIT(31))) {
				emit = 1;
				logged++;
				last = start + 2100;
			}
			failed++;
		}
		printk(KERN_INFO "V168_GAP %u %u %u %u %u\n", i, emit, failed, logged, last);
	}
	return 0;
}
