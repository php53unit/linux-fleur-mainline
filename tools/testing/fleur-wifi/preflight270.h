/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/of_address.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>

/* Проверяем описание и наличие клиента до изменения EMI. MMIO не открываем. */
static int miel_preflight270(void)
{
	struct device_node *np = of_find_node_by_path("/wifi@18000000");
	struct platform_device *pdev;
	struct resource csr;
	int ret = -ENODEV;

	if (!np || !of_device_is_compatible(np, "mediatek,wifi"))
		goto out;
	if (of_address_to_resource(np, 0, &csr)) {
		pr_info("MIEL19 V270 csr=missing before_emi=1\n");
		goto out;
	}
	if (!of_device_is_available(np)) {
		pr_info("MIEL19 V270 client=disabled before_emi=1\n");
		goto out;
	}
	pdev = of_find_device_by_node(np);
	if (pdev) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, 0);

		if (res && res->start == csr.start && res->end == csr.end)
			ret = 0;
		put_device(&pdev->dev);
	}
out:
	of_node_put(np);
	return ret;
}
