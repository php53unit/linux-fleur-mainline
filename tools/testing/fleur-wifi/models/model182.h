static int run182(void)
{
	struct wake181 w = {};
	int irq = irq_alloc_desc(NUMA_NO_NODE);
	int owners[2], registered = 0, refs = 0, ret = 0;

	if (irq < 0)
		return irq;
	irq_set_chip_data(irq, &w);
	irq_set_chip_and_handler(irq, &chip181, handle_simple_irq);
	irq_clear_status_flags(irq, IRQ_NOREQUEST);
	while (registered < 2) {
		ret = request_irq(irq, handler181, IRQF_SHARED, "fleur-share",
				  &owners[registered]);
		if (ret)
			goto out;
		registered++;
		ret = enable_irq_wake(irq);
		if (ret)
			goto out;
		refs++;
	}
	/* Ошибка контроллера должна проявиться лишь на последней ссылке.
	 * До успешного повтора оставляем её обработчик зарегистрированным. */
	w.reject_off = true;
	while (refs) {
		ret = disable_irq_wake(irq);
		printk(KERN_INFO "V182_DROP %d %d %u %u %u\n", refs, ret,
		       w.on, w.off, irqd_is_wakeup_set(irq_get_irq_data(irq)));
		if (ret) {
			if (!w.reject_off || refs != 1 || ret != -EIO)
				goto out;
			w.reject_off = false;
			continue;
		}
		refs--;
		free_irq(irq, &owners[--registered]);
	}
out:
	w.reject_off = false;
	while (refs > 0) {
		if (disable_irq_wake(irq))
			break;
		refs--;
	}
	while (registered)
		free_irq(irq, &owners[--registered]);
	irq_set_chip_and_handler(irq, NULL, NULL);
	irq_set_chip_data(irq, NULL);
	irq_free_desc(irq);
	return ret;
}
