struct start210 {
	struct state209 state;
	struct completion ready;
	wait_queue_head_t wait;
	u8 flags, resetting, reason;
};

static int thread210(void *data)
{
	struct start210 *s = data;

	if (s->flags & BIT(0))
		s->reason = 1;
	else if (s->resetting)
		s->reason = 2;
	else {
		/* Нормальную ветвь удерживаем до публикации и запроса остановки. */
		complete(&s->ready);
		wait_event(s->wait, kthread_should_stop());
	}
	thread209(&s->state);
	if (s->reason)
		complete(&s->ready);
	return 0;
}

static int run210(void)
{
	unsigned int mode;

	for (mode = 0; mode < 8; mode++) {
		struct start210 s = { .flags = mode & 1, .resetting = (mode & 2) != 0 };
		struct task_struct *task;
		bool ready, publish, stale;
		int ret;

		mutex_init(&s.state.lock);
		init_completion(&s.state.cleaned);
		init_completion(&s.ready);
		init_waitqueue_head(&s.wait);
		task = kthread_create(thread210, &s, "fleur-entry");
		if (IS_ERR(task))
			return PTR_ERR(task);
		get_task_struct(task);
		wake_up_process(task);
		ready = wait_for_completion_timeout(&s.ready, HZ) != 0;
		mutex_lock(&s.state.lock);
		publish = ready && (!(mode & 4) || !s.state.closed);
		if (publish) {
			s.state.owner = task;
			s.state.pid = task_pid_nr(task);
		}
		mutex_unlock(&s.state.lock);
		ret = kthread_stop(task);
		stale = s.state.owner == task;
		s.state.owner = NULL;
		put_task_struct(task);
		if (!ready || ret || !completion_done(&s.state.cleaned))
			return -EIO;
		printk(KERN_INFO "V210_START %u %u %u %u\n", mode, s.reason, publish, stale);
	}
	return 0;
}
