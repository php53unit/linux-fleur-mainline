/* Вход в SER и закрытие используют одну точку сериализации. */
static void start145(struct owner144 *o, struct ser142 *s)
{
	if (!o->closing)
		step142(s, BIT(2));
}

static int run145(void)
{
	u32 i;

	for (i = 0; i < 192; i++) {
		struct owner144 o = {};
		struct ser142 s = { .enabled = true };
		u32 phase = i / 64;
		bool masked = i & BIT(0), synced = i & BIT(1);
		bool halted = i & BIT(2), idle = i & BIT(3);
		bool cancelled = i & BIT(4), drained = i & BIT(5);
		bool pending = phase == 1;
		u32 first;

		/* IRQ до закрытия, между проверкой HALT и публикацией либо после. */
		if (!phase)
			start145(&o, &s);
		first = s.ack;
		s.ack = 0;
		o.closing = true;
		if (pending)
			start145(&o, &s);

		/* Синхронизация без маски не исключает новый IRQ. Прерванное
		 * ожидание не считается подтверждением выхода HIF.
		 */
		o.busy = !(masked && synced && halted && idle);
		if (!o.busy && cancelled)
			s.timer = 0;
		close144(&o, drained && cancelled);

		/* Проверяем также повторный вход из IDLE после отмены таймера. */
		s.state = ERR_RECOV_STOP_IDLE;
		start145(&o, &s);
		printk(KERN_INFO "V145_IRQ %u %u %u %u %u %u\n",
		       i, first, s.ack, s.timer, o.busy, o.released);
	}
	return 0;
}
