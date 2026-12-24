static int cycle183(unsigned int mode)
{
	struct irq_chip chip = chip181;
	struct wake181 w = {};
	int irq = irq_alloc_desc(NUMA_NO_NODE);
	int ret, on;
	bool armed;

	if (irq < 0)
		return irq;
	/* Проверяем флаг независимо от наличия callback, не меняя GIC гостя. */
	if (mode & 1)
		chip.irq_set_wake = NULL;
	if (mode & 2)
		chip.flags |= IRQCHIP_SKIP_SET_WAKE;
	irq_set_chip_data(irq, &w);
	irq_set_chip_and_handler(irq, &chip, handle_simple_irq);
	irq_clear_status_flags(irq, IRQ_NOREQUEST);
	ret = request_irq(irq, handler181, IRQF_SHARED, "fleur-skip", &w);
	if (!ret) {
		on = enable_irq_wake(irq);
		armed = irqd_is_wakeup_set(irq_get_irq_data(irq));
		if (!on)
			ret = disable_irq_wake(irq);
		printk(KERN_INFO "V183_SKIP %u %d %u %u %u %u\n", mode, on,
		       armed, w.on, w.off, irqd_is_wakeup_set(irq_get_irq_data(irq)));
		free_irq(irq, &w);
	}
	irq_set_chip_and_handler(irq, NULL, NULL);
	irq_set_chip_data(irq, NULL);
	irq_free_desc(irq);
	return ret;
}

static int run183(void)
{
	unsigned int mode;

	for (mode = 0; mode < 4; mode++) {
		int ret = cycle183(mode);

		if (ret)
			return ret;
	}
	return 0;
}
