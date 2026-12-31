static int run206(void)
{
	unsigned int mode;

	for (mode = 0; mode < 3; mode++) {
		struct state204 old = { .early = true, .present = true, .id = 42 };
		struct state204 separate = {};
		struct state204 *next = mode == 2 ? &separate : &old;
		struct task_struct *task;
		int ret;

		init_completion(&old.signal);
		task = kthread_run(thread204, &old, "fleur-reuse");
		if (IS_ERR(task))
			return PTR_ERR(task);
		if (!wait_for_completion_timeout(&old.signal, HZ)) {
			kthread_stop(task);
			return -ETIMEDOUT;
		}
		/* Имитируем только публикацию двух полей. Обе области остаются
		 * живы до выхода старого потока, completion не переиспользуется. */
		if (mode != 1) {
			next->present = true;
			next->id = 73;
		}
		ret = kthread_stop(task);
		if (ret)
			return ret;
		if (mode == 1) {
			next->present = true;
			next->id = 73;
		}
		printk(KERN_INFO "V206_REUSE %u %u %d\n", mode, next->present, next->id);
	}
	return 0;
}
