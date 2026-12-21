// SPDX-License-Identifier: GPL-2.0-only
/* Заглушка поставщика SSPM для проверки fw_devlink без обращения к SSPM. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>

static int sspm391_probe(struct platform_device *pdev)
{
	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781") ||
	    !pdev->dev.of_node ||
	    !of_device_is_compatible(pdev->dev.of_node, "xiaomi,miel-v23-sspm"))
		return -ENODEV;
	return 0;
}

static const struct of_device_id sspm391_ids[] = {
	{ .compatible = "xiaomi,miel-v23-sspm" },
	{}
};

static struct platform_driver sspm391_driver = {
	.probe = sspm391_probe,
	.driver = {
		.name = "sspm-stub391",
		.of_match_table = sspm391_ids,
		.suppress_bind_attrs = true,
	},
};
module_platform_driver(sspm391_driver);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur SSPM supplier stub for VCN18 provider preflight");
