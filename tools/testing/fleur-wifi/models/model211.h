static int run211(void)
{
	unsigned int mode;

	for (mode = 0; mode < 6; mode++) {
		struct start210 s = {};
		struct task_struct *task;
		unsigned int phase = mode % 3;
		bool ready, publish;
		int ret;

		mutex_init(&s.state.lock);
		init_completion(&s.state.cleaned);
		init_completion(&s.ready);
		init_waitqueue_head(&s.wait);
		/* Фаза 0 оставляет сброс снятым, фаза 1 задаёт его до старта. */
		s.resetting = phase == 1;
		task = kthread_create(thread210, &s, "fleur-reset");
		if (IS_ERR(task))
			return PTR_ERR(task);
		get_task_struct(task);
		wake_up_process(task);
		ready = wait_for_completion_timeout(&s.ready, HZ) != 0;
		mutex_lock(&s.state.lock);
		/* Во второй фазе сигнал готовности уже получен. */
		if (ready && phase == 2)
			s.resetting = 1;
		publish = ready && !s.state.closed && (mode < 3 || !s.resetting);
		if (publish) {
			s.state.owner = task;
			s.state.pid = task_pid_nr(task);
		}
		mutex_unlock(&s.state.lock);
		ret = kthread_stop(task);
		put_task_struct(task);
		if (!ready || ret || s.state.owner)
			return -EIO;
		printk(KERN_INFO "V211_RESET %u %u %u %u\n", mode, s.reason,
		       s.resetting, publish);
	}
	return 0;
}
