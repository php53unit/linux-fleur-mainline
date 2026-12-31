static int run220(void)
{
	unsigned int i;

	for (i = 0; i < 32; i++) {
		unsigned int handler = i & 3;
		bool no_ack = i & 4, resetting = i & 8, bus_failed = i & 16;
		unsigned int ms = 0;

		/* Первые три обработчика входят в таблицу исключений.
		 * Ноль означает отсутствие запуска, а не немедленный тайм-аут. */
		if (handler == 3)
			ms = no_ack || resetting || bus_failed ? 300 : 2000;
		printk(KERN_INFO "V220_TIMER %u %u %u\n", i, !!ms, ms);
	}
	return 0;
}
