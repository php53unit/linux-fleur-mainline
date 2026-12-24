struct state198 {
	struct completion done;
	unsigned int cpu;
	u8 enabled, observed;
};

static irqreturn_t handler198(int irq, void *cookie)
{
	struct state198 *s = cookie;

	s->cpu = smp_processor_id();
	s->observed = READ_ONCE(s->enabled);
	disable_irq_nosync(irq);
	WRITE_ONCE(s->enabled, 0);
	complete(&s->done);
	return IRQ_HANDLED;
}

static int cycle198(unsigned int irq, bool early, bool publish_first, bool nested)
{
	struct state198 s = {};
	unsigned int cpu;
	bool masked;
	int ret;

	init_completion(&s.done);
	irq_set_status_flags(irq, IRQ_DISABLE_UNLAZY);
	ret = request_irq(irq, handler198, IRQF_SHARED, "fleur-order", &s);
	if (ret)
		return ret;
	migrate_disable();
	cpu = smp_processor_id();
	ret = irq_set_affinity(irq, cpumask_of(cpu));
	if (ret)
		goto out;
	disable_irq(irq);
	if (nested)
		disable_irq_nosync(irq);
	if (early) {
		ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
		if (ret)
			goto out;
	}
	/* Не ставим ожидание или диагностику между включением и записью HAL. */
	if (publish_first)
		WRITE_ONCE(s.enabled, 1);
	enable_irq(irq);
	if (!publish_first)
		WRITE_ONCE(s.enabled, 1);
	if (nested) {
		/* Проверяем, что ранняя запись сама по себе не снимает второй запрет. */
		ret = irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked);
		if (ret)
			goto out;
		printk(KERN_INFO "V199_DEPTH %u %u %u\n", READ_ONCE(s.enabled),
		       masked, completion_done(&s.done));
		enable_irq(irq);
	}
	if (!early)
		ret = irq_set_irqchip_state(irq, IRQCHIP_STATE_PENDING, true);
	if (!ret && !wait_for_completion_timeout(&s.done, msecs_to_jiffies(100)))
		ret = -ETIMEDOUT;
	if (!ret)
		ret = irq_get_irqchip_state(irq, IRQCHIP_STATE_MASKED, &masked);
	if (!ret && publish_first)
		printk(KERN_INFO "V199_ORDER %u %u %u %u %u %u\n", early, nested,
		       cpu == s.cpu, s.observed, READ_ONCE(s.enabled), masked);
	else if (!ret)
		printk(KERN_INFO "V198_ORDER %u %u %u %u %u\n", early,
		       cpu == s.cpu, s.observed, READ_ONCE(s.enabled), masked);
out:
	migrate_enable();
	free_irq(irq, &s);
	return ret;
}
