static int run188(void)
{
	const unsigned int ids[] = { 317, 8191, 8192 };
	struct irq_common_data common = {};
	struct irq_data data = { .common = &common };
	unsigned int i, forwarded;

	/* Локальные данные IRQ. Моделируем ветви Xiaomi без записи в GIC. */
	for (i = 0; i < ARRAY_SIZE(ids); i++) {
		data.hwirq = ids[i];
		for (forwarded = 0; forwarded < 2; forwarded++) {
			bool dir;

			if (forwarded)
				irqd_set_forwarded_to_vcpu(&data);
			else
				irqd_clr_forwarded_to_vcpu(&data);
			dir = irqd_to_hwirq(&data) < 8192 &&
			      !irqd_is_forwarded_to_vcpu(&data);
			printk(KERN_INFO "V188_DIR %u %u %u\n", ids[i], forwarded, dir);
		}
	}
	return 0;
}
