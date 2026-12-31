// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/of.h>
#include <linux/regulator/consumer.h>
#include <linux/regulator/driver.h>
#include <linux/regulator/machine.h>

static int state, starts, stops;

static int enabled281(struct regulator_dev *rdev)
{
	return state;
}

static int start281(struct regulator_dev *rdev)
{
	starts++;
	state = 1;
	return 0;
}

static int stop281(struct regulator_dev *rdev)
{
	stops++;
	/* Считаем вызов, но не снимаем чужой исходный запрос. */
	if (starts)
		state = 0;
	return 0;
}

static const struct regulator_ops ops281 = {
	.is_enabled = enabled281, .enable = start281, .disable = stop281,
	.list_voltage = regulator_list_voltage_linear,
};

static const struct regulator_desc desc281 = {
	.name = "fleur-virt281", .type = REGULATOR_VOLTAGE,
	.ops = &ops281, .owner = THIS_MODULE,
	.fixed_uV = 1800000, .min_uV = 1800000, .n_voltages = 1,
};

#ifndef TEST282
static int __init probe281_init(void)
{
	struct regulator_init_data init = {
		.constraints = { .min_uV = 1800000, .max_uV = 1800000,
			.valid_ops_mask = REGULATOR_CHANGE_STATUS },
	};
	struct regulator_config cfg = { .init_data = &init };
	struct regulator_dev *rdev;
	struct regulator *reg;
	struct device *dev;
	int i, ret = -ENODEV;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	dev = root_device_register("virt281");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	cfg.dev = dev;
	rdev = regulator_register(dev, &desc281, &cfg);
	if (IS_ERR(rdev)) {
		ret = PTR_ERR(rdev);
		goto out;
	}
	reg = regulator_get_optional(dev, desc281.name);
	if (IS_ERR(reg)) {
		ret = PTR_ERR(reg);
		goto remove;
	}
	for (i = 0; i < 2; i++) {
		state = i;
		starts = stops = 0;
		ret = regulator_enable(reg);
		if (ret)
			break;
		ret = regulator_disable(reg);
		if (ret)
			break;
		pr_info("PROBE281 initial=%d enable_calls=%d disable_calls=%d final=%d\n",
			i, starts, stops, state);
	}
	regulator_put(reg);
remove:
	regulator_unregister(rdev);
out:
	root_device_unregister(dev);
	return ret ?: -ENODEV;
}
module_init(probe281_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt regulator callback check");
#endif
