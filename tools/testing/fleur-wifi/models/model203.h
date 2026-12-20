struct state203 {
	struct work_struct work;
	struct completion started, release, finished;
	atomic_t calls;
	bool released;
};

static void worker203(struct work_struct *work)
{
	struct state203 *s = container_of(work, struct state203, work);

	complete(&s->started);
	s->released = wait_for_completion_timeout(&s->release, 5 * HZ) != 0;
	complete(&s->finished);
}

static irqreturn_t handler203(int irq, void *cookie)
{
	struct state203 *s = cookie;

	atomic_inc(&s->calls);
	schedule_work(&s->work);
	return IRQ_HANDLED;
}

static int run203(unsigned int irq)
{
	struct state203 s = { .calls = ATOMIC_INIT(0) };
	DECLARE_COMPLETION_ONSTACK(peer);
	int ret;

	init_completion(&s.started);
	init_completion(&s.release);
	init_completion(&s.finished);
	INIT_WORK_ONSTACK(&s.work, worker203);
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-peer", &peer);
	if (ret)
		goto drain;
	ret = request_irq(irq, handler203, IRQF_SHARED, "fleur-source", &s);
	if (ret)
		goto drop_peer;
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (!ret && (!wait_for_completion_timeout(&peer, HZ) ||
		     !wait_for_completion_timeout(&s.started, HZ)))
		ret = -ETIMEDOUT;
	synchronize_irq(irq);
	free_irq(irq, &s);
	if (ret)
		goto drop_peer;
	/* Вторая инъекция проверяет живую линию после снятия источника работ. */
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (!ret && !wait_for_completion_timeout(&peer, HZ))
		ret = -ETIMEDOUT;
	synchronize_irq(irq);
	if (!ret)
		printk(KERN_INFO "V203_AFTER %d %u\n", atomic_read(&s.calls),
		       completion_done(&s.finished));
drop_peer:
	free_irq(irq, &peer);
drain:
	/* Состояние на стеке должно пережить все обращения из рабочей очереди. */
	complete_all(&s.release);
	flush_work(&s.work);
	if (!ret)
		printk(KERN_INFO "V203_DRAIN %u %u\n", s.released,
		       completion_done(&s.finished));
	destroy_work_on_stack(&s.work);
	return ret;
}
