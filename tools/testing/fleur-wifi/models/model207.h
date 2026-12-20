struct state207 {
	struct task_struct *owner;
	struct completion ready;
	wait_queue_head_t wait;
	bool guarded, pair;
	struct mutex lock;
	pid_t pid;
};

static int thread207(void *data)
{
	struct state207 *s = data;

	if (!s->pair)
		WRITE_ONCE(s->pid, task_pid_nr(current));
	complete(&s->ready);
	wait_event(s->wait, kthread_should_stop());
	/* Сравнение и очистка одной операцией исключают смену владельца
	 * между отдельной проверкой и записью NULL. */
	if (s->pair) {
		/* Обе записи принадлежат одному владельцу и меняются вместе. */
		mutex_lock(&s->lock);
		if (s->owner == current) {
			s->owner = NULL;
			s->pid = -1;
		}
		mutex_unlock(&s->lock);
		return 0;
	}
	if (s->guarded)
		cmpxchg(&s->owner, current, NULL);
	else
		WRITE_ONCE(s->owner, NULL);
	WRITE_ONCE(s->pid, -1);
	return 0;
}

static int run207(void)
{
	unsigned int mode;

	for (mode = 0; mode < 6; mode++) {
		struct state207 s = { .guarded = mode & 1 || mode == 4, .pair = mode == 5 };
		struct task_struct *tasks[2];
		int ret = 0, n = 0;

		mutex_init(&s.lock);
		init_waitqueue_head(&s.wait);
		while (n < (mode < 2 ? 1 : 2)) {
			struct task_struct *task;

			init_completion(&s.ready);
			task = kthread_create(thread207, &s, "fleur-owner-%d", n);
			if (IS_ERR(task)) {
				ret = PTR_ERR(task);
				break;
			}
			tasks[n++] = task;
			wake_up_process(task);
			if (s.pair) {
				mutex_lock(&s.lock);
				s.owner = task;
				s.pid = task_pid_nr(task);
				mutex_unlock(&s.lock);
			} else {
				WRITE_ONCE(s.owner, task);
			}
			if (!wait_for_completion_timeout(&s.ready, HZ)) {
				ret = -ETIMEDOUT;
				break;
			}
		}
		/* Оба указателя для остановки сохраняем независимо от общего поля. */
		if (n && kthread_stop(tasks[0]))
			ret = -EIO;
		if (!ret && mode >= 4) {
			mutex_lock(&s.lock);
			printk(KERN_INFO "V208_PAIR %u %u %u %u\n", s.pair,
			       s.owner == tasks[1], s.pid == task_pid_nr(tasks[1]), s.pid == -1);
			mutex_unlock(&s.lock);
		} else if (!ret)
			printk(KERN_INFO "V207_OWNER %u %u %u\n", mode, !s.owner,
			       n == 2 && s.owner == tasks[1]);
		if (n == 2 && kthread_stop(tasks[1]))
			ret = -EIO;
		if (ret || s.owner || s.pid != -1)
			return -EIO;
	}
	return 0;
}
