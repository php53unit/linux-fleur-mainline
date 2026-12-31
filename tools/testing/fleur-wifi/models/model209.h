#include <linux/sched/task.h>

struct state209 {
	struct mutex lock;
	struct completion cleaned;
	struct task_struct *owner;
	pid_t pid;
	bool closed;
};

static int thread209(void *data)
{
	struct state209 *s = data;

	mutex_lock(&s->lock);
	s->closed = true;
	if (s->owner == current) {
		s->owner = NULL;
		s->pid = -1;
	}
	mutex_unlock(&s->lock);
	complete(&s->cleaned);
	return 0;
}

static int run209(void)
{
	unsigned int mode;

	for (mode = 0; mode < 3; mode++) {
		struct state209 s = { .pid = -1 };
		struct task_struct *task;
		bool cleaned, published;
		int ret;

		mutex_init(&s.lock);
		init_completion(&s.cleaned);
		task = kthread_create(thread209, &s, "fleur-early");
		if (IS_ERR(task))
			return PTR_ERR(task);
		/* Поток может выйти сам. Держим ссылку до очистки общего поля. */
		get_task_struct(task);
		if (mode != 1) {
			wake_up_process(task);
			cleaned = wait_for_completion_timeout(&s.cleaned, HZ) != 0;
		}
		mutex_lock(&s.lock);
		published = mode != 2 || !s.closed;
		if (published) {
			s.owner = task;
			s.pid = task_pid_nr(task);
		}
		mutex_unlock(&s.lock);
		if (mode == 1) {
			wake_up_process(task);
			cleaned = wait_for_completion_timeout(&s.cleaned, HZ) != 0;
		}
		ret = kthread_stop(task);
		printk(KERN_INFO "V209_EXIT %u %u %u %u %u\n", mode, published,
		       s.closed, s.owner == task, s.pid != -1);
		s.owner = NULL;
		s.pid = -1;
		put_task_struct(task);
		if (!cleaned || ret)
			return -EIO;
	}
	return 0;
}
