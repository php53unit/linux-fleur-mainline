static irqreturn_t halt194(int irq, void *cookie)
{
	disable_irq_nosync(irq);
	complete(cookie);
	return IRQ_NONE;
}

/* Состояние GIC читаем отдельно от программного запрета IRQ в Linux. */
static int snapshot195(unsigned int irq, bool unlazy, bool enabled)
{
	bool masked, pending, active;

	if (irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_PENDING, &pending) ||
	    irq_get_irqchip_state(irq, IRQCHIP_STATE_ACTIVE, &active))
		return -EIO;
	printk(KERN_INFO "V195_GIC %u %u %u %u %u\n",
	       unlazy, enabled, masked, pending, active);
	return 0;
}

static int cycle194(unsigned int irq, bool unlazy)
{
	DECLARE_COMPLETION_ONSTACK(halt);
	DECLARE_COMPLETION_ONSTACK(peer);
	unsigned long timeout = msecs_to_jiffies(100);
	bool masked, blocked, resumed;
	int ret;

	if (unlazy)
		irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, halt194, IRQF_SHARED, "fleur-halt", &halt);
	if (ret)
		return ret;
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-peer", &peer);
	if (ret) {
		free_irq(irq, &halt);
		return ret;
	}
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (!ret && !wait_for_completion_timeout(&peer, timeout))
		ret = -ETIMEDOUT;
	free_irq(irq, &halt);
	/* После free_irq второго владельца оставляем на линии. Возвращаем
	 * только то отключение, которое выполнил снятый обработчик. */
	if (!completion_done(&halt)) {
		ret = -EIO;
		goto out;
	}
	if (ret || irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked) ||
	    irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true)) {
		enable_irq(irq);
		ret = -EIO;
		goto out;
	}
	blocked = !wait_for_completion_timeout(&peer, timeout);
	ret = snapshot195(irq, unlazy, false);
	enable_irq(irq);
	if (ret)
		goto out;
	resumed = wait_for_completion_timeout(&peer, timeout) != 0;
	synchronize_irq(irq);
	ret = snapshot195(irq, unlazy, true);
	if (ret)
		goto out;
	/* Проверяем работоспособность линии отдельно от повтора старого события. */
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (!ret && !wait_for_completion_timeout(&peer, timeout))
		ret = -ETIMEDOUT;
	printk(KERN_INFO "V194_HALT %u %u %u %u %d\n", unlazy, masked, blocked, resumed, ret);
out:
	free_irq(irq, &peer);
	return ret;
}
