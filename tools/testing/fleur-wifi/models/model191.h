static irqreturn_t observer191(int irq, void *cookie)
{
	/* В этой модели событие заявляет только соседний владелец. */
	atomic_inc(cookie);
	return IRQ_NONE;
}

static int cycle191(unsigned int irq, bool clear)
{
	DECLARE_COMPLETION_ONSTACK(peer);
	atomic_t old = ATOMIC_INIT(0), next = ATOMIC_INIT(0);
	unsigned long timeout = msecs_to_jiffies(100);
	bool masked, pending, seen, fresh;
	int ret, calls;

	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-peer", &peer);
	if (ret)
		return ret;
	ret = request_irq(irq, observer191, IRQF_SHARED, "fleur-old", &old);
	if (ret)
		goto drop_peer;
	disable_irq(irq);
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	free_irq(irq, &old);
	if (ret || atomic_read(&old) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending) || !pending) {
		ret = -EIO;
		goto resume;
	}
	ret = request_irq(irq, observer191, IRQF_SHARED, "fleur-new", &next);
	if (ret)
		goto resume;
	ret = -EIO;
	if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) || !masked ||
	    (clear && irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, false))) {
		free_irq(irq, &next);
		goto resume;
	}
	enable_irq(irq);
	seen = wait_for_completion_timeout(&peer, timeout) != 0;
	/* Первый обработчик будит поток до окончания обхода общей линии. */
	synchronize_irq(irq);
	calls = atomic_read(&next);
	if (!irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true)) {
		fresh = wait_for_completion_timeout(&peer, timeout) != 0;
		synchronize_irq(irq);
		printk(KERN_INFO "V191_SHARED %u %u %d %u %d\n", clear, seen,
		       calls, fresh, atomic_read(&next));
		if (fresh && seen != clear && calls == seen && atomic_read(&next) == calls + 1)
			ret = 0;
	}
	free_irq(irq, &next);
	goto drop_peer;
resume:
	enable_irq(irq);
drop_peer:
	free_irq(irq, &peer);
	return ret;
}
