/* Предлагаемый протокол. Переходы владельца считаем сериализованными. */
struct owner144 {
	bool closing, busy, released, reset;
};

static void close144(struct owner144 *o, bool drained)
{
	o->closing = true;
	/* Даже после ухода обработчика необходимо подтверждение остановки DMA. */
	if (!o->busy && drained)
		o->released = true;
}

static int run144(void)
{
	u32 mask, phase, drained;

	for (mask = 0; mask < 32; mask++)
	for (phase = 0; phase < 4; phase++)
	for (drained = 0; drained < 2; drained++) {
		struct owner144 o = {};
		struct ser142 s = { .enabled = true };
		u32 visited = 0;
		bool valid, early;

		step142(&s, BIT(2));
		s.ack = 0;
		if (!phase)
			close144(&o, drained);
		if (!o.closing) {
			o.busy = true;
			if (phase == 1)
				close144(&o, drained);
			valid = reuse143(mask, &visited);
			if (phase == 2)
				close144(&o, drained);
			if (o.released)
				return -EINVAL;
			if (!valid || o.closing) {
				o.reset = true;
				o.closing = true;
			} else {
				step142(&s, BIT(3));
			}
			o.busy = false;
		}
		if (o.closing) {
			s.enabled = false;
			s.timer = 0;
			/* Поздние сигналы не должны возобновить обмен. */
			step142(&s, BIT(3));
			step142(&s, BIT(4));
			step142(&s, BIT(5));
		}
		early = o.released;
		if (o.closing)
			close144(&o, drained);
		printk(KERN_INFO "V144_SER %u %u %u %u %u %u %u %u %u %u %u\n",
		       mask, phase, drained, visited, early, o.released, o.reset,
		       s.ack, s.trace, s.stopped, s.timer);
	}
	return 0;
}
