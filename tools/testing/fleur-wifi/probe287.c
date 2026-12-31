// SPDX-License-Identifier: GPL-2.0
#define TEST282
#include "probe281.c"

static struct task_struct *reader;
static int calls, answer;

static int capture287(struct regulator_dev *rdev)
{
	int ret = enabled281(rdev);

	/* Учитываем только синхронное чтение инициатора, пока идёт get. */
	if (READ_ONCE(reader) == current) {
		calls++;
		answer = ret;
	}
	return ret;
}

static int cycle287(struct device *dev, struct regulator_dev *rdev, int before, int after)
{
	struct regulator *reg;
	int observed, ret = 0;
	u32 users;
	bool inherited, match;

	starts = stops = calls = 0;
	state = before;
	answer = -ENODATA;
	WRITE_ONCE(reader, current);
	reg = regulator_get_exclusive(dev, desc281.name);
	WRITE_ONCE(reader, NULL);
	if (IS_ERR(reg))
		return PTR_ERR(reg);

	state = after;
	observed = regulator_is_enabled(reg);
	inherited = calls == 1 && answer > 0;
	/* Внутренний счётчик нужен только для сравнения и аварийной
	 * очистки изолированного стенда при расхождении. */
	users = READ_ONCE(rdev->use_count);
	match = calls == 1 && inherited == users;
	if (match ? inherited : !!users)
		ret = regulator_disable(reg);
	regulator_put(reg);
	pr_info("PROBE287 before=%d after=%d calls=%d answer=%d users=%u stops=%d final=%d\n",
		before, observed, calls, answer, users, stops, state);
	if (!match || starts || READ_ONCE(rdev->use_count))
		return -EUCLEAN;
	return ret;
}

static int __init probe287_init(void)
{
	struct regulator_init_data init = {
		.constraints = { .min_uV = 1800000, .max_uV = 1800000,
			.valid_ops_mask = REGULATOR_CHANGE_STATUS },
	};
	struct regulator_config cfg = { .init_data = &init };
	static struct regulator_desc desc;
	static struct regulator_ops ops;
	struct regulator_dev *rdev;
	struct device *dev;
	int i, rc = 0;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	dev = root_device_register("virt287");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	cfg.dev = dev;
	desc = desc281;
	ops = ops281;
	ops.is_enabled = capture287;
	desc.ops = &ops;
	rdev = regulator_register(dev, &desc, &cfg);
	if (IS_ERR(rdev)) {
		root_device_unregister(dev);
		return PTR_ERR(rdev);
	}
	for (i = 0; i < 6 && !rc; i++)
		rc = cycle287(dev, rdev, i < 4 ? i >> 1 : -EAGAIN, i & 1);
	regulator_unregister(rdev);
	root_device_unregister(dev);
	return rc ?: -ENODEV;
}
module_init(probe287_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt exclusive acquisition readback check");
