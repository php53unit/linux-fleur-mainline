/* SPDX-License-Identifier: GPL-2.0-only */
/* Тестовый IRQ с флагом GICv3. */
static bool wrong_name, extra_wake, fail_second;
module_param(fail_second, bool, 0444);
module_param(wrong_name, bool, 0444);
module_param(extra_wake, bool, 0444);

static struct irq_chip test_chip = {
	.name = "pm25-test",
	.flags = IRQCHIP_SKIP_SET_WAKE,
};

static irqreturn_t test_handler(int irq, void *p)
{
	return IRQ_HANDLED;
}

static unsigned int created;

static void test_destroy(void)
{
	while (created) {
		struct wake_line *line = &lines[--created];

		if (created == 1 && extra_wake)
			disable_irq_wake(line->irq);
		disable_irq_wake(line->irq);
		free_irq(line->irq, line);
		irq_free_desc(line->irq);
	}
}

static int test_create(void)
{
	int ret;

	while (created < ARRAY_SIZE(lines)) {
		struct wake_line *line = &lines[created];
		const char *name = created && wrong_name ? "other" : line->name;

		/* Не удерживать свой модуль через request_irq. */
		ret = __irq_alloc_descs(-1, 1, 1, numa_node_id(), NULL, NULL);
		if (ret < 0)
			goto fail;
		line->irq = ret;
		irq_set_chip_and_handler(line->irq, &test_chip, handle_simple_irq);
		irq_clear_status_flags(line->irq, IRQ_NOREQUEST);
		ret = request_irq(line->irq, test_handler, 0, name, line);
		if (ret)
			goto free_desc;
		ret = enable_irq_wake(line->irq);
		if (ret)
			goto free;
		if (created && extra_wake) {
			ret = enable_irq_wake(line->irq);
			if (ret) {
				disable_irq_wake(line->irq);
				goto free;
			}
		}
		created++;
		continue;
free:
		free_irq(line->irq, line);
free_desc:
		irq_free_desc(line->irq);
		goto fail;
	}
	return 0;
fail:
	test_destroy();
	return ret;
}
