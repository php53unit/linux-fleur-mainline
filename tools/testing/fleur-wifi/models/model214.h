#include <linux/kthread.h>

struct state214 {
	wait_queue_head_t wait;
	struct completion delivered, consumed;
	unsigned long flags;
	unsigned int calls, passes, gated_irq;
	bool open;
};

static irqreturn_t handler214(int irq, void *cookie)
{
	struct state214 *s = cookie;

	if (s->gated_irq)
		disable_irq_nosync(irq);
	s->calls++;
	set_bit(1, &s->flags);
	wake_up_interruptible(&s->wait);
	complete(&s->delivered);
	return IRQ_HANDLED;
}

static int thread214(void *data)
{
	struct state214 *s = data;

	for (;;) {
		wait_event_interruptible(s->wait, kthread_should_stop() ||
					 (READ_ONCE(s->open) && test_bit(1, &s->flags)));
		if (kthread_should_stop())
			return 0;
		if (test_and_clear_bit(1, &s->flags)) {
			s->passes++;
			if (s->gated_irq)
				enable_irq(s->gated_irq);
			complete(&s->consumed);
		}
	}
}

static int cycle214(unsigned int irq, bool split)
{
	struct state214 s = { .open = split };
	struct task_struct *task;
	int ret, i;

	init_waitqueue_head(&s.wait);
	init_completion(&s.delivered);
	init_completion(&s.consumed);
	task = kthread_run(thread214, &s, "fleur-spi-hif");
	if (IS_ERR(task))
		return PTR_ERR(task);
	ret = request_irq(irq, handler214, 0, "fleur-spi-hif", &s);
	if (ret)
		goto stop;
	for (i = 0; i < 2; i++) {
		ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
		if (ret)
			break;
		ret = -ETIMEDOUT;
		if (!wait_for_completion_timeout(&s.delivered, HZ))
			break;
		/* Разделяем доставки в GIC, меняем только время чтения бита. */
		synchronize_irq(irq);
		if (!split && i == 1) {
			WRITE_ONCE(s.open, true);
			wake_up_interruptible(&s.wait);
		}
		if ((split || i) && !wait_for_completion_timeout(&s.consumed, HZ))
			break;
		ret = 0;
	}
	free_irq(irq, &s);
stop:
	kthread_stop(task);
	if (!ret)
		printk(KERN_INFO "V214_HIF %u %u %u %lu\n", split, s.calls, s.passes, s.flags);
	return ret;
}
