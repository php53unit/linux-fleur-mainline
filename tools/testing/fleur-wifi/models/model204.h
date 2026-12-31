#include <linux/kthread.h>

struct state204 {
	struct completion signal;
	bool early, present;
	int id;
};

static int thread204(void *data)
{
	struct state204 *s = data;

	if (s->early)
		complete(&s->signal);
	else {
		s->present = false;
		s->id = -1;
		complete(&s->signal);
	}
	/* Удерживаем поток до kthread_stop, чтобы отдельно наблюдать
	 * состояние после сигнала и после последнего обращения к данным. */
	for (;;) {
		set_current_state(TASK_UNINTERRUPTIBLE);
		if (kthread_should_stop())
			break;
		schedule();
	}
	__set_current_state(TASK_RUNNING);
	if (s->early) {
		s->present = false;
		s->id = -1;
	}
	return 0;
}

static int run204(void)
{
	unsigned int early;

	for (early = 0; early < 2; early++) {
		struct state204 s = { .early = early, .present = true, .id = 42 };
		struct task_struct *task;
		bool signaled, present;
		int id, ret;

		init_completion(&s.signal);
		task = kthread_run(thread204, &s, "fleur-hif");
		if (IS_ERR(task))
			return PTR_ERR(task);
		signaled = wait_for_completion_timeout(&s.signal, HZ) != 0;
		present = signaled && s.present;
		id = signaled ? s.id : 0;
		ret = kthread_stop(task);
		if (!signaled || ret)
			return -EIO;
		printk(KERN_INFO "V204_EXIT %u %u %d %u %d\n", early, present,
		       id, s.present, s.id);
	}
	return 0;
}
