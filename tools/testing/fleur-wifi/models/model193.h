struct state193 {
	unsigned long flags;
	unsigned int entries, disable_calls;
	irqreturn_t result;
};

static irqreturn_t handler193(int irq, void *cookie)
{
	struct state193 *s = cookie;

	/* Считаем вызов HAL без доступа к HIF и без маскирования общего SPI. */
	s->entries++;
	s->disable_calls++;
	if (test_bit(0, &s->flags)) {
		s->result = IRQ_NONE;
	} else {
		set_bit(1, &s->flags);
		s->result = IRQ_HANDLED;
	}
	return s->result;
}

static int cycle193(unsigned int irq, unsigned int flags)
{
	struct state193 s = { .flags = flags };
	DECLARE_COMPLETION_ONSTACK(peer);
	int ret;

	ret = request_irq(irq, handler193, IRQF_SHARED, "fleur-axi", &s);
	if (ret)
		return ret;
	ret = request_irq(irq, handler189, IRQF_SHARED, "fleur-peer", &peer);
	if (!ret) {
		ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
		if (!ret && !wait_for_completion_timeout(&peer, msecs_to_jiffies(100)))
			ret = -ETIMEDOUT;
		free_irq(irq, &peer);
	}
	free_irq(irq, &s);
	if (!ret)
		printk(KERN_INFO "V193_AXI %u %u %u %lu %u\n", flags, s.entries,
		       s.disable_calls, s.flags, s.result);
	return ret;
}
