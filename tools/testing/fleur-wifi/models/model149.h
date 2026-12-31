static int run149(void)
{
	const u32 ready[] = {0, 1, 20000, 20001};
	u32 i;

	for (i = 0; i < 256; i++) {
		struct trace135 dma = { .mask = 10, .busy = i & 1 ? 101 : 100 };
		struct trace136 slp = { .ready_at = ready[(i >> 1) & 3] };
		u32 before = i & 8 ? 0xa5000011 : 0xa5000001;
		u32 written = before | BIT(4);
		bool latched = !(i & 16), drained = i & 32;
		bool reset = i & 64, frozen = i & 128;
		bool allow;

		if (!slp.ready_at)
			slp.reg = BIT(16);
		stop135(&dma);
		sequence136(&slp, reset);
		if (slp.bad)
			return -EINVAL;

		/* Отдельное решение стенда до сброса. Сохранение настройки
		 * APSRC не заменяет подтверждения завершения транзакций.
		 */
		allow = reset && frozen && latched && dma.idle && drained &&
			slp.ready_at && !slp.requests && (slp.reg & BIT(16));
		printk(KERN_INFO "V149_ACK %u %x %u %x %u %u %u %u\n",
		       i, written, dma.idle, dma.reset, slp.polls,
		       slp.requests, slp.writes, allow);
	}
	return 0;
}
