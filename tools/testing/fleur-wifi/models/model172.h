static int run172(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		struct rx171 rx = { .irq = i & 3, .u4NoMoreRfb = (i >> 2) & 7 };
		u8 ser = i >> 5 & 3;
		bool stopped = (ser & 0xfe) == 2;
		u32 limit = i & 128 ? 3 : 1;
		u32 calls = 0, passes = 0;

		/* Синтетический одиночный IRQ. Программную маску намеренно
		 * оставляем до конца, чтобы проверить ограничение числа проходов.
		 */
		while (passes < limit) {
			u32 status = rx.irq ? BIT(1) : 0;

			if (rx.u4NoMoreRfb)
				status |= BIT(1);
			if (!status)
				break;
			passes++;
			if ((status & 6) && !stopped) {
				calls++;
				dispatch171(&rx);
			}
			rx.irq = 0;
		}
		printk(KERN_INFO "V172_IST %u %u %u %u\n", i, passes, calls, rx.trace);
	}
	return 0;
}
