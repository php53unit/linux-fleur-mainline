struct state207 {
	struct task_struct *owner;
	struct completion ready;
	wait_queue_head_t wait;
	bool guarded;
};

static int thread207(void *data)
{
	struct state207 *s = data;

	complete(&s->ready);
	wait_event(s->wait, kthread_should_stop());
	/* Сравнение и очистка одной операцией исключают смену владельца
	 * между отдельной проверкой и записью NULL. */
	if (s->guarded)
		cmpxchg(&s->owner, current, NULL);
	else
		WRITE_ONCE(s->owner, NULL);
	return 0;
}

static int run207(void)
{
	unsigned int mode;

	for (mode = 0; mode < 4; mode++) {
		struct state207 s = { .guarded = mode & 1 };
		struct task_struct *tasks[2];
		int ret = 0, n = 0;

		init_waitqueue_head(&s.wait);
		while (n < 1 + (mode >> 1)) {
			struct task_struct *task;

			init_completion(&s.ready);
			task = kthread_create(thread207, &s, "fleur-owner-%d", n);
			if (IS_ERR(task)) {
				ret = PTR_ERR(task);
				break;
			}
			tasks[n++] = task;
			wake_up_process(task);
			WRITE_ONCE(s.owner, task);
			if (!wait_for_completion_timeout(&s.ready, HZ)) {
				ret = -ETIMEDOUT;
				break;
			}
		}
		/* Оба указателя для остановки сохраняем независимо от общего поля. */
		if (n && kthread_stop(tasks[0]))
			ret = -EIO;
		if (!ret)
			printk(KERN_INFO "V207_OWNER %u %u %u\n", mode, !s.owner,
			       n == 2 && s.owner == tasks[1]);
		if (n == 2 && kthread_stop(tasks[1]))
			ret = -EIO;
		if (ret || s.owner)
			return -EIO;
	}
	return 0;
}
