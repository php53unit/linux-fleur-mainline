// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include "route56.h"

static int __init probe302_init(void)
{
	struct device_node *client, *provider;
	bool old;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	client = of_find_node_by_path("/miel-wifi-resources");
	provider = of_find_node_by_path("/sspm@10400000");
	if (client && provider) {
		/* Изолируем только сравнение строки из open50 v53. */
		old = !strcmp(of_node_full_name(provider), "/sspm@10400000");
		pr_info("PROBE302 full_path=%d route=%d\n", old, route56(client));
	}
	of_node_put(provider);
	of_node_put(client);
	return -ENODEV;
}
module_init(probe302_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt PMIC route check");
