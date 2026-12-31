struct irq180 {
	bool registered, wake;
	u32 requests, wakes, releases;
};

static int setup180(struct irq180 *s, int request, int wake)
{
	s->requests++;
	if (request)
		return request;
	s->registered = true;
	s->wakes++;
	s->wake = !wake;
	/* В ELF Xiaomi обе ветви после irq_set_irq_wake сходятся
	 * на обнулении w21. Результат пробуждения учитываем отдельно. */
	return 0;
}

static int run180(void)
{
	u32 i;

	for (i = 0; i < 64; i++) {
		struct irq180 s = {};
		int request = i & 1 ? -EBUSY : 0;
		int wake = i & 2 ? -EINVAL : 0;
		int first = setup180(&s, request, wake);
		int second = 1;

		/* Только модель учёта регистрации. Состояние контроллера
		 * пробуждения после free_irq не выводим из счётчика вызовов. */
		if ((i & 4) && s.registered) {
			s.releases++;
			s.registered = false;
		}
		if ((i & 8) && !s.registered)
			second = setup180(&s, i & 16 ? -EBUSY : 0, i & 32 ? -EINVAL : 0);
		printk(KERN_INFO "V180_IRQ %u %d %d %u %u %u %u %u\n", i, first,
		       second, s.requests, s.wakes, s.releases, s.registered, s.registered && s.wake);
	}
	return 0;
}
