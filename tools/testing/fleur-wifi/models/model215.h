static int cycle215(unsigned int irq, unsigned int extra)
{
	struct state214 s = { .gated_irq = irq };
	struct task_struct *task;
	bool masked, pending;
	unsigned int i;
	int ret;

	init_waitqueue_head(&s.wait);
	init_completion(&s.delivered);
	init_completion(&s.consumed);
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler214, 0, "fleur-gated", &s);
	if (ret)
		return ret;
	task = kthread_run(thread214, &s, "fleur-gated");
	if (IS_ERR(task)) {
		ret = PTR_ERR(task);
		goto drop;
	}
	ret = -EIO;
	if (irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true) ||
	    !wait_for_completion_timeout(&s.delivered, HZ))
		goto stop;
	synchronize_irq(irq);
	if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) || !masked)
		goto stop;
	/* Поток ещё не допущен. Проверяем каждую установку одного бита GIC. */
	for (i = 0; i < extra; i++)
		if (irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true) ||
		    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending) || !pending)
			goto stop;
	WRITE_ONCE(s.open, true);
	wake_up_interruptible(&s.wait);
	if (!wait_for_completion_timeout(&s.consumed, HZ) ||
	    (extra && !wait_for_completion_timeout(&s.consumed, HZ)))
		goto stop;
	ret = 0;
stop:
	/* Поток возвращает разрешение IRQ, поэтому ждём его до free_irq. */
	kthread_stop(task);
	synchronize_irq(irq);
	if (!ret && (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
		     irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending)))
		ret = -EIO;
	if (!ret)
		printk(KERN_INFO "V215_GATE %u %u %u %lu %u %u\n",
		       extra, s.calls, s.passes, s.flags, masked, pending);
drop:
	free_irq(irq, &s);
	return ret;
}
