// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/irq.h>
#include <linux/of_irq.h>
#include <linux/of_platform.h>
#include "csr274.h"

static unsigned long mapped_hw277(unsigned int irq)
{
	struct irq_data *data = irq ? irq_get_irq_data(irq) : NULL;

	return data ? irqd_to_hwirq(data) : 0;
}

static int __init probe277_init(void)
{
	struct device_node *np, *first;
	struct platform_device *pdev;
	unsigned int global = 0, local = 0;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	np = of_find_node_by_path("/wifi@18000000");
	if (!np)
		return -ENODEV;
	/* Повторяем поиск glBusSetIrq, включая узлы со статусом disabled. */
	first = of_find_compatible_node(NULL, NULL, "mediatek,wifi");
	if (first)
		global = irq_of_parse_and_map(first, 0);
	pdev = of_find_device_by_node(np);
	if (pdev && of_device_is_available(np) && miel_csr274(pdev))
		local = irq_of_parse_and_map(pdev->dev.of_node, 0);
	pr_info("PROBE277 same=%d global_hw=%lu local_hw=%lu\n",
		first == np, mapped_hw277(global), mapped_hw277(local));
	if (pdev)
		put_device(&pdev->dev);
	of_node_put(first);
	of_node_put(np);
	return -ENODEV;
}
module_init(probe277_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt IRQ node selection check");
