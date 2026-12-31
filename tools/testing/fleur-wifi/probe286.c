// SPDX-License-Identifier: GPL-2.0
#define TEST282
#include "probe281.c"

static int __init probe286_init(void)
{
	struct regulator_init_data init = {
		.constraints = { .min_uV = 1800000, .max_uV = 1800000,
			.valid_ops_mask = REGULATOR_CHANGE_STATUS },
	};
	struct regulator_config cfg = { .init_data = &init };
	struct regulator_dev *rdev;
	struct device *dev;
	int i, ret = 0;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	dev = root_device_register("virt286");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	cfg.dev = dev;
	rdev = regulator_register(dev, &desc281, &cfg);
	if (IS_ERR(rdev)) {
		root_device_unregister(dev);
		return PTR_ERR(rdev);
	}
	for (i = 0; i < 6; i++) {
		struct regulator *reg;
		int initial = i < 4 ? i >> 1 : -EAGAIN;
		int observed;
		u32 users;

		starts = stops = 0;
		state = initial;
		reg = regulator_get_exclusive(dev, desc281.name);
		if (IS_ERR(reg)) {
			ret = PTR_ERR(reg);
			break;
		}
		state = i & 1;
		observed = regulator_is_enabled(reg);
		/* Только у изолированного поставщика стенда без других клиентов.
		 * Внутренний счётчик не является API потребителя. */
		users = READ_ONCE(rdev->use_count);
		if (users)
			ret = regulator_disable(reg);
		regulator_put(reg);
		pr_info("PROBE286 get=%d observed=%d users=%u starts=%d stops=%d final=%d\n",
			initial, observed, users, starts, stops, state);
		if (ret || READ_ONCE(rdev->use_count))
			break;
	}
	regulator_unregister(rdev);
	root_device_unregister(dev);
	return ret ?: -ENODEV;
}
module_init(probe286_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt exclusive regulator acquisition check");
