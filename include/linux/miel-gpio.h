/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_GPIO_H
#define MIEL_GPIO_H
#include <linux/gpio/consumer.h>
#include <linux/gpio/driver.h>
#include <linux/of.h>

/* WMT хранит номер. Только у проверенного контроллера Miel первая
 * ячейка прямо задаёт смещение вывода, вторая содержит флаги.
 */
static inline int miel_gpio_number(const struct device_node *node,
				   const char *property, int index)
{
	struct of_phandle_args args;
	struct gpio_device *gdev;
	struct gpio_desc *desc;
	int ret;

	ret = of_parse_phandle_with_args(node, property, "#gpio-cells", index, &args);
	if (ret)
		return ret;
	if (args.args_count != 2 ||
	    !of_device_is_compatible(args.np, "mediatek,mt6781-pinctrl")) {
		of_node_put(args.np);
		return -EINVAL;
	}
	gdev = gpio_device_find_by_fwnode(of_fwnode_handle(args.np));
	of_node_put(args.np);
	if (!gdev)
		return -EPROBE_DEFER;
	desc = gpio_device_get_desc(gdev, args.args[0]);
	ret = IS_ERR(desc) ? PTR_ERR(desc) : desc_to_gpio(desc);
	gpio_device_put(gdev);
	return ret;
}
#endif
