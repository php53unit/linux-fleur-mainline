/* SPDX-License-Identifier: GPL-2.0-only */
struct rail253 {
	bool on, blocked, unreadable;
	int attempts;
};

static int enabled253(struct regulator_dev *rd)
{
	struct rail253 *r = rdev_get_drvdata(rd);

	return r->unreadable ? -EIO : r->on;
}

static int enable253(struct regulator_dev *rd)
{
	struct rail253 *r = rdev_get_drvdata(rd);

	r->on = true;
	return -ETIMEDOUT;
}

static int disable253(struct regulator_dev *rd)
{
	struct rail253 *r = rdev_get_drvdata(rd);

	r->attempts++;
	if (r->blocked)
		return -EUCLEAN;
	r->on = false;
	return 0;
}

static const struct regulator_ops ops253 = {
	.is_enabled = enabled253, .enable = enable253, .disable = disable253,
	.list_voltage = regulator_list_voltage_linear,
};

static int run253(void)
{
	struct regulator_consumer_supply map = REGULATOR_SUPPLY("test253", "fleur253");
	struct regulator_init_data init = {
		.constraints.valid_ops_mask = REGULATOR_CHANGE_STATUS,
		.num_consumer_supplies = 1, .consumer_supplies = &map,
	};
	struct rail253 rail = {};
	struct device *dev = root_device_register("fleur253");
	struct regulator_config cfg = { .dev = dev, .init_data = &init, .driver_data = &rail };
	struct regulator_desc desc = desc252;
	struct regulator_dev *rd;
	int i, ret = 0;

	if (IS_ERR(dev))
		return PTR_ERR(dev);
	desc.name = "fleur-test253";
	desc.ops = &ops253;
	rd = regulator_register(dev, &desc, &cfg);
	if (IS_ERR(rd)) {
		ret = PTR_ERR(rd);
		goto out;
	}
	for (i = 0; i < 3; i++) {
		struct regulator *v;
		int rc, state, off = -ENODATA;
		u32 users;

		rail = (struct rail253){};
		v = regulator_get_exclusive(dev, "test253");
		if (IS_ERR(v)) {
			ret = PTR_ERR(v);
			break;
		}
		rc = regulator_enable(v);
		regulator_put(v);
		rail.blocked = i == 1;
		rail.unreadable = i == 2;
		v = regulator_get_exclusive(dev, "test253");
		if (IS_ERR(v)) {
			ret = PTR_ERR(v);
			break;
		}
		users = rd->use_count;
		state = regulator_is_enabled(v);
		if (users && state == 1)
			off = regulator_disable(v);
		printk(KERN_INFO "V253_GET %d %d %d %u %d %d %d %u\n",
		       i, rc, state, users, off, rail.attempts, rail.on, rd->use_count);
		/* Только уборка фиктивного поставщика после фиксации результата. */
		if (rd->use_count) {
			rail.blocked = false;
			ret = regulator_disable(v);
		}
		regulator_put(v);
		if (ret)
			break;
	}
	regulator_unregister(rd);
out:
	root_device_unregister(dev);
	return ret;
}
