static int cycle196(unsigned int irq, bool keep_peer)
{
	DECLARE_COMPLETION_ONSTACK(peer);
	DECLARE_COMPLETION_ONSTACK(owner);
	bool masked;
	int ret;

	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-owner", &owner);
	if (ret)
		return ret;
	if (keep_peer)
		ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-peer", &peer);
	free_irq(irq, &owner);
	if (ret)
		return ret;

	/* Не задаём флаг заново. Проверяем его эффект до первого события. */
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-rebind", &owner);
	if (!ret) {
		disable_irq_nosync(irq);
		ret = irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked);
		enable_irq(irq);
		if (!ret)
			ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
		if (!ret && !wait_for_completion_timeout(&owner, msecs_to_jiffies(100)))
			ret = -ETIMEDOUT;
		free_irq(irq, &owner);
		if (!ret)
			printk(KERN_INFO "V196_MASK %u %u %u\n", keep_peer, masked,
			       completion_done(&peer));
	}
	if (keep_peer)
		free_irq(irq, &peer);
	return ret;
}
