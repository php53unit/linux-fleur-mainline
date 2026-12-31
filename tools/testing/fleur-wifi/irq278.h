/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/of_irq.h>
#include <linux/irq.h>

/* Сначала сверяем описание, чтобы не отображать посторонний IRQ. */
static bool miel_irq278(struct platform_device *pdev)
{
	struct device_node *np = pdev->dev.of_node;
	struct of_phandle_args spec;
	struct irq_data *data;
	bool match;
	int irq;

	if (of_property_present(np, "interrupts-extended") ||
	    of_property_count_u32_elems(np, "interrupts") != 3 ||
	    of_irq_parse_one(np, 0, &spec))
		return false;
	match = of_device_is_compatible(spec.np, "arm,gic-v3") &&
		spec.args_count == 3 && !spec.args[0] &&
		spec.args[1] == 285 && spec.args[2] == IRQ_TYPE_LEVEL_HIGH;
	of_node_put(spec.np);
	if (!match)
		return false;
	irq = platform_get_irq_optional(pdev, 0);
	if (irq <= 0)
		return false;
	/* Номер SPI отсчитывается от аппаратного номера 32 в GIC. */
	data = irq_get_irq_data(irq);
	return data && irqd_to_hwirq(data) == 317 &&
		irq_get_trigger_type(irq) == IRQ_TYPE_LEVEL_HIGH;
}
