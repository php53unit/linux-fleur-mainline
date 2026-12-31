// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/of_irq.h>

static int __init probe276_init(void)
{
	struct of_phandle_args irq;
	struct device_node *np;
	bool profile = false;
	unsigned int mapped = 0;
	int parsed;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	np = of_find_node_by_path("/wifi@18000000");
	if (!np)
		return -ENODEV;
	parsed = !of_irq_parse_one(np, 0, &irq);
	if (parsed) {
		/* Разбор трёх ячеек ещё не гарантирует отображение в домене GIC. */
		profile = of_device_is_compatible(irq.np, "arm,gic-v3") &&
			irq.args_count == 3 && irq.args[0] == 0 &&
			irq.args[1] == 285 && irq.args[2] == IRQ_TYPE_LEVEL_HIGH;
		of_node_put(irq.np);
		if (of_device_is_available(np))
			mapped = irq_of_parse_and_map(np, 0);
	}
	pr_info("PROBE276 parsed=%d profile=%d mapped=%d\n",
		parsed, profile, !!mapped);
	/* Отображение может принадлежать ядру. Каждая проба в отдельной ВМ. */
	of_node_put(np);
	return -ENODEV;
}
module_init(probe276_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt IRQ mapping check");
