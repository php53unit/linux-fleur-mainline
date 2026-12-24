static int run173(void)
{
	u32 i;

	for (i = 0; i < 128; i++) {
		unsigned long flags = 0;
		u32 j, wakes = 0, trace = 0, pending = 0;
		bool packet = i & 1, retry = i & 2;

		if (i & 4)
			set_bit(1, &flags);
		if (i & 8)
			set_bit(19, &flags);
		if (i & 16)
			set_bit(0, &flags);
		for (j = 0; j < (i & 64 ? 2 : 1); j++) {
			if (packet && retry) {
				set_bit(19, &flags);
				wakes++;
			}
		}

		/* Две принудительные проверки, без моделирования планировщика.
		 * При аппаратном событии второй test_and_clear_bit пропускается.
		 */
		for (j = 0; j < 2; j++) {
			bool irq = test_and_clear_bit(1, &flags);

			if (irq || test_and_clear_bit(19, &flags)) {
				bool blocked = test_bit(0, &flags) || (i & 32);

				trace = trace * 10 + (blocked ? 3 : irq ? 1 : 2);
			}
			if (!j)
				pending = test_bit(19, &flags);
		}
		printk(KERN_INFO "V173_RFB %u %u %u %u %lx\n", i, wakes, pending, trace, flags);
	}
	return 0;
}
