static int run212(void)
{
	unsigned int mode;

	for (mode = 0; mode < 4; mode++) {
		struct start210 s = { .resetting = mode & 1 };
		struct task_struct *task;
		bool ready, exited, reset_at_end = mode & 2;
		int ret;

		mutex_init(&s.state.lock);
		init_completion(&s.state.cleaned);
		init_completion(&s.ready);
		init_waitqueue_head(&s.wait);
		task = kthread_create(thread210, &s, "fleur-probe");
		if (IS_ERR(task))
			return PTR_ERR(task);
		get_task_struct(task);
		wake_up_process(task);
		ready = wait_for_completion_timeout(&s.ready, HZ) != 0;
		/* Моделируем позднюю проверку при нулевом статусе probe.
		 * Значение в этой точке может отличаться от прочитанного HIF. */
		mutex_lock(&s.state.lock);
		exited = s.state.closed;
		mutex_unlock(&s.state.lock);
		ret = kthread_stop_put(task);
		if (ret || !ready)
			return -EIO;
		printk(KERN_INFO "V212_PROBE %u %u %u %u\n", mode, exited,
		       !reset_at_end, !reset_at_end && !exited);
	}
	return 0;
}
