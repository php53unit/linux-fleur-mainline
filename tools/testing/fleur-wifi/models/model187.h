struct counts187 {
	unsigned int handled, eoi;
};

static void eoi187(struct irq_data *data)
{
	struct counts187 *c = irq_data_get_irq_chip_data(data);

	c->eoi++;
}

static irqreturn_t handler187(int irq, void *cookie)
{
	struct counts187 *c = cookie;

	c->handled++;
	return IRQ_HANDLED;
}

static int cycle187(bool conditional)
{
	struct irq_chip chip = {
		.name = "fleur-eoi",
		.irq_mask = mask181,
		.irq_unmask = mask181,
		.irq_eoi = eoi187,
		.flags = conditional ? IRQCHIP_EOI_IF_HANDLED : 0,
	};
	struct counts187 c = {};
	int irq = irq_alloc_desc(NUMA_NO_NODE);
	int ret, step;

	if (irq < 0)
		return irq;
	irq_set_chip_data(irq, &c);
	irq_set_chip_and_handler(irq, &chip, handle_fasteoi_irq);
	irq_modify_status(irq, IRQ_NOREQUEST, IRQ_LEVEL | IRQ_TYPE_LEVEL_HIGH);
	ret = request_irq(irq, handler187, IRQF_SHARED, "fleur-eoi", &c);
	if (ret)
		goto out;
	/* После включения сначала наблюдаем счётчики без новой инъекции.
	 * У виртуальной линии нет физического источника повторного уровня. */
	for (step = 0; step < 4; step++) {
		if (step == 1)
			disable_irq(irq);
		if (step == 2)
			enable_irq(irq);
		else
			ret = generic_handle_irq_safe(irq);
		printk(KERN_INFO "V187_EOI %u %d %d %u %u\n",
		       conditional, step, ret, c.handled, c.eoi);
		if (ret) {
			if (step == 1)
				enable_irq(irq);
			break;
		}
	}
	free_irq(irq, &c);
out:
	irq_set_chip_and_handler(irq, NULL, NULL);
	irq_set_chip_data(irq, NULL);
	irq_free_desc(irq);
	return ret;
}

static int run187(void)
{
	int ret = cycle187(false);

	return ret ? ret : cycle187(true);
}
