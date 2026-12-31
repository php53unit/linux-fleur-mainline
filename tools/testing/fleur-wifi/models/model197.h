struct state197 {
	struct completion done;
	u8 enabled;
};

static irqreturn_t handler197(int irq, void *cookie)
{
	struct state197 *s = cookie;

	disable_irq_nosync(irq);
	WRITE_ONCE(s->enabled, 0);
	complete(&s->done);
	return IRQ_HANDLED;
}

static int cycle197(unsigned int irq, unsigned int mode)
{
	struct state197 s = {};
	unsigned long timeout = msecs_to_jiffies(100);
	bool masked, seen;
	int ret;

	init_completion(&s.done);
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler197, IRQF_SHARED, "fleur-hal", &s);
	if (ret)
		return ret;
	disable_irq(irq);
	if (mode == 2)
		disable_irq_nosync(irq);
	enable_irq(irq);
	/* Задаём оба порядка явно, без предположений о задержке обработчика. */
	if (mode != 1)
		WRITE_ONCE(s.enabled, 1);
	ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (ret)
		goto out;
	seen = wait_for_completion_timeout(&s.done, timeout) != 0;
	if (mode == 1)
		WRITE_ONCE(s.enabled, 1);
	ret = irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked);
	if (ret)
		goto out;
	printk(KERN_INFO "V197_FLAG %u %u %u %u\n",
	       mode, seen, READ_ONCE(s.enabled), masked);
	if (mode == 2 && !seen) {
		/* Снимаем оставшееся отключение и проверяем отложенную доставку. */
		enable_irq(irq);
		if (!wait_for_completion_timeout(&s.done, timeout))
			ret = -ETIMEDOUT;
	}
out:
	free_irq(irq, &s);
	return ret;
}
