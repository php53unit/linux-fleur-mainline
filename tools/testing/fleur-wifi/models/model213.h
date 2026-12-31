struct state213 {
	struct completion start, request, reply;
	wait_queue_head_t wait;
	bool halt, resetting;
};

static int thread213(void *data)
{
	struct state213 *s = data;

	complete(&s->start);
	if (!s->halt && !s->resetting) {
		if (!wait_for_completion_timeout(&s->request, HZ))
			return -ETIMEDOUT;
		complete(&s->reply);
		wait_event(s->wait, kthread_should_stop());
	}
	return 0;
}

static int run213(void)
{
	unsigned int mode;

	for (mode = 0; mode < 4; mode++) {
		struct state213 s = { .halt = mode & 1, .resetting = mode & 2 };
		struct task_struct *task;
		bool started, replied;
		int ret;

		init_completion(&s.start);
		init_completion(&s.request);
		init_completion(&s.reply);
		init_waitqueue_head(&s.wait);
		task = kthread_create(thread213, &s, "fleur-check");
		if (IS_ERR(task))
			return PTR_ERR(task);
		get_task_struct(task);
		wake_up_process(task);
		started = wait_for_completion_timeout(&s.start, HZ) != 0;
		/* Условие опыта одинаково во всех режимах: внешний статус
		 * опубликован. Ответ может дать только поток этого запуска. */
		complete(&s.request);
		replied = wait_for_completion_timeout(&s.reply, msecs_to_jiffies(100)) != 0;
		ret = kthread_stop_put(task);
		if (!started || ret)
			return -EIO;
		printk(KERN_INFO "V213_REPLY %u %u %u %u\n", mode, s.halt, s.resetting, replied);
	}
	return 0;
}
