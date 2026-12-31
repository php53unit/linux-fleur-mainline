// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include "preflight270.h"
#include "csr274.h"

static int __init probe274_init(void)
{
	struct device_node *np;
	struct platform_device *pdev;
	struct resource *res;
	int old;
	bool exact;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;

	old = miel_preflight270();
	np = of_find_node_by_path("/wifi@18000000");
	if (!np)
		return -ENODEV;
	pdev = of_find_device_by_node(np);
	of_node_put(np);
	res = pdev ? platform_get_resource(pdev, IORESOURCE_MEM, 0) : NULL;
	exact = !old && pdev && miel_csr274(pdev);
	pr_info("PROBE274 pdev=%d mem=%d v270=%d exact=%d\n",
		!!pdev, !!res, old, exact);
	if (pdev)
		put_device(&pdev->dev);
	/* Только снимок описания. Драйвер не регистрируем. */
	return -ENODEV;
}
module_init(probe274_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt CSR resource check");
