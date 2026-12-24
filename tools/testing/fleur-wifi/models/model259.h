/* SPDX-License-Identifier: GPL-2.0 */
struct race259 {
	struct owner258 owner;
	struct work_struct work;
	struct completion paused, resume;
	int group, result;
};

static int pause259(struct owner258 *o)
{
	struct race259 *s = container_of(o, struct race259, owner);

	if (o->packets != s->group)
		return 0;
	complete(&s->paused);
	return wait_for_completion_timeout(&s->resume, msecs_to_jiffies(3000)) ? 0 : -ETIME;
}

static int enter259(struct owner258 *o, bool axi)
{
	const struct reserved_mem conn = { .base = 0xbf000000, .size = 5 * SZ_1M };
	const struct reserved_mem wifi = { .base = 0xbe000000, .size = 6 * SZ_1M };
	const struct miel_bounds pools = { &conn, &wifi };

	return prepare258(o, &pools, wifi.base, wifi.size, READ_ONCE(o->epoch), axi);
}

static void work259(struct work_struct *work)
{
	struct race259 *s = container_of(work, struct race259, work);

	s->result = enter259(&s->owner, false);
}

static int run259(void)
{
	int i;

	for (i = 0; i < 7; i++) {
		struct race259 s = {
			.owner = { .epoch = 1, .exclusive = true, .empty = true,
				   .bus.exchange = exchange258, .wait_reply = pause259 },
			.group = i % 2 + 1,
		};
		struct owner258 *o = &s.owner;
		int busy = -ETIME, again;

		mutex_init(&o->lock);
		init_completion(&s.paused);
		init_completion(&s.resume);
		INIT_WORK_ONSTACK(&s.work, work259);
		schedule_work(&s.work);
		if (wait_for_completion_timeout(&s.paused, msecs_to_jiffies(3000))) {
			busy = enter259(o, true);
			/* Изменение приходит от внешнего владельца, пока транспорт спит. */
			if (i == 2 || i == 3)
				WRITE_ONCE(o->epoch, 2);
			if (i == 4 || i == 5)
				WRITE_ONCE(o->exclusive, false);
		}
		complete(&s.resume);
		flush_work(&s.work);
		destroy_work_on_stack(&s.work);
		if (i == 6)
			o->epoch = 2;
		again = enter259(o, true);
		printk(KERN_INFO "V259_RACE %d %d %d %d %d %d %d\n",
		       i, busy, s.result, again, o->packets, o->ready, o->blocked);
	}
	return 0;
}
