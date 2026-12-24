static int cycle190(unsigned int irq, unsigned int mode)
{
	DECLARE_COMPLETION_ONSTACK(old);
	DECLARE_COMPLETION_ONSTACK(next);
	unsigned long timeout = msecs_to_jiffies(100);
	bool pending, masked, delivered, fresh;
	int ret;

	/* Освобождение последнего обработчика сбрасывает IRQ_DISABLE_UNLAZY. */
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-old", &old);
	if (ret)
		return ret;
	disable_irq(irq);
	ret = irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked);
	if (!ret && masked)
		ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	free_irq(irq, &old);
	if (ret || !masked || completion_done(&old) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending))
		return -EIO;

	/* IRQF_NO_AUTOEN несовместим с IRQF_SHARED в гостевом ядре. */
	ret = request_irq(irq, handler189, mode ? IRQF_NO_AUTOEN : IRQF_SHARED,
			  "fleur-next", &next);
	if (ret)
		return ret;
	ret = -EIO;
	if (mode) {
		if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) || !masked)
			goto out;
		if (mode == 2 && irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, false))
			goto out;
		enable_irq(irq);
	}
	delivered = wait_for_completion_timeout(&next, timeout) != 0;
	/* Отсутствие старого события не должно объясняться неработающей линией. */
	if (irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true))
		goto out;
	fresh = wait_for_completion_timeout(&next, timeout) != 0;
	printk(KERN_INFO "V190_REBIND %u %u %u %u\n", mode, pending, delivered, fresh);
	if (pending && delivered == (mode != 2) && fresh)
		ret = 0;
out:
	free_irq(irq, &next);
	return ret;
}
