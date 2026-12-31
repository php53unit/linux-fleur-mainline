static int run205(void)
{
	struct state204 threads[3] = {};
	struct task_struct *tasks[3];
	unsigned int count = 0, mode;
	int ret = 0;

	/* HIF сообщает о завершении до очистки. Два других потока
	 * очищают свои поля до сигнала и не используют данные HIF. */
	while (count < ARRAY_SIZE(tasks)) {
		struct state204 *s = &threads[count];
		struct task_struct *task;
		long waited;

		s->early = count == 0;
		s->present = true;
		s->id = 42;
		init_completion(&s->signal);
		task = kthread_run(thread204, s, "fleur-stop-%u", count);
		if (IS_ERR(task)) {
			ret = PTR_ERR(task);
			goto stop;
		}
		tasks[count++] = task;
		waited = wait_for_completion_interruptible_timeout(&s->signal, HZ);
		if (waited <= 0) {
			ret = waited ? waited : -ETIMEDOUT;
			goto stop;
		}
	}
	for (mode = 0; mode < 3; mode++) {
		DECLARE_COMPLETION_ONSTACK(oid);
		unsigned long flags = mode ? BIT(2) : 0;
		bool sent = false;

		if (mode == 2)
			complete(&oid);
		if (test_and_clear_bit(2, &flags) && !completion_done(&oid)) {
			complete(&oid);
			sent = true;
		}
		printk(KERN_INFO "V205_WAIT %u %u %u %u %u %u\n", mode, sent,
		       completion_done(&oid), threads[0].present,
		       threads[1].present, threads[2].present);
	}
stop:
	while (count)
		if (kthread_stop(tasks[--count]))
			ret = -EIO;
	if (!ret)
		printk(KERN_INFO "V205_JOIN %u %d\n", threads[0].present, threads[0].id);
	return ret;
}
