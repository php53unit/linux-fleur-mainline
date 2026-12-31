/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/regulator/consumer.h>
#include <linux/regulator/driver.h>
#include <linux/regulator/machine.h>

struct rail252 {
	int mode, on, enables, disables;
};

static int enabled252(struct regulator_dev *rdev)
{
	struct rail252 *r = rdev_get_drvdata(rdev);

	return r->on;
}

static int enable252(struct regulator_dev *rdev)
{
	struct rail252 *r = rdev_get_drvdata(rdev);

	r->enables++;
	/* Одинаковый тайм-аут возможен и до смены состояния, и после неё. */
	r->on = r->mode != 1;
	return r->mode ? -ETIMEDOUT : 0;
}

static int disable252(struct regulator_dev *rdev)
{
	struct rail252 *r = rdev_get_drvdata(rdev);

	r->disables++;
	r->on = 0;
	return 0;
}

static const struct regulator_ops ops252 = {
	.is_enabled = enabled252, .enable = enable252, .disable = disable252,
	.list_voltage = regulator_list_voltage_linear,
};

static const struct regulator_desc desc252 = {
	.name = "fleur-test252", .type = REGULATOR_VOLTAGE, .owner = THIS_MODULE,
	.ops = &ops252, .n_voltages = 1, .fixed_uV = 1800000, .min_uV = 1800000,
};

static int run252(void)
{
	struct regulator_consumer_supply map = REGULATOR_SUPPLY("test252", "fleur252");
	struct regulator_init_data init = {
		.constraints.valid_ops_mask = REGULATOR_CHANGE_STATUS,
		.num_consumer_supplies = 1, .consumer_supplies = &map,
	};
	struct rail252 rail = {};
	struct device *dev = root_device_register("fleur252");
	struct regulator_config cfg = { .dev = dev, .init_data = &init, .driver_data = &rail };
	struct regulator_dev *rd;
	int i, ret = 0;

	if (IS_ERR(dev))
		return PTR_ERR(dev);
	rd = regulator_register(dev, &desc252, &cfg);
	if (IS_ERR(rd)) {
		ret = PTR_ERR(rd);
		goto out;
	}
	for (i = 0; i < 3; i++) {
		struct regulator *v;
		int rc, state;
		u32 users;

		rail = (struct rail252){ .mode = i };
		v = regulator_get_exclusive(dev, "test252");
		if (IS_ERR(v)) {
			ret = PTR_ERR(v);
			break;
		}
		rc = regulator_enable(v);
		state = regulator_is_enabled(v);
		users = rd->use_count;
		if (!rc)
			ret = regulator_disable(v);
		regulator_put(v);
		printk(KERN_INFO "V252_CORE %d %d %d %u %d %d %d %u\n",
		       i, rc, state, users, rail.enables, rail.disables, rail.on, rd->use_count);
		if (ret)
			break;
	}
	regulator_unregister(rd);
out:
	root_device_unregister(dev);
	return ret;
}
