/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_REAR
static int identify(struct board *b, struct i2c_adapter *bus)
{
	u8 addr[] = { 0, 0x16 };
	u8 data[2] = {};
	struct i2c_msg msgs[] = {
		{ .addr = 0x10, .len = 2, .buf = addr },
		{ .addr = 0x10, .len = 2, .flags = I2C_M_RD, .buf = data },
	};
	int ret;

	pr_info("I2C4 combined ID request\n");
	ret = i2c_transfer(bus, msgs, ARRAY_SIZE(msgs));
	if (ret != ARRAY_SIZE(msgs))
		return ret < 0 ? ret : -EIO;
	pr_info("register 0x0016 = 0x%02x%02x\n", data[0], data[1]);
	return data[0] == 0x04 && data[1] == 0x71 ? 0 : -ENODEV;
}

#else
static int read_reg(struct board *b, struct i2c_adapter *bus, u8 dev, u16 reg,
		    u8 *data, u16 len)
{
	u8 addr[] = { reg >> 8, reg };
	struct i2c_msg msgs[] = {
		{ .addr = dev, .len = 2, .buf = addr },
		{ .addr = dev, .len = len, .flags = I2C_M_RD, .buf = data },
	};
	int ret = ready(b);

	if (ret)
		return ret;
	pr_info("I2C8 read dev=%02x register=%04x bytes=%u\n", dev, reg, len);
	ret = i2c_transfer(bus, msgs, ARRAY_SIZE(msgs));
	return ret == ARRAY_SIZE(msgs) ? 0 : (ret < 0 ? ret : -EIO);
}

static int identify(struct board *b, struct i2c_adapter *bus)
{
	u8 vendor, data[2];
	int ret;

	ret = read_reg(b, bus, 0x51, 1, &vendor, 1);
	if (ret)
		return ret;
	pr_info("supplier=%02x\n", vendor);
	if (vendor == 3) {
		ret = read_reg(b, bus, 0x10, 0, data, 2);
		if (ret)
			return ret;
		/* В Android у Semco к физическому ID прибавляется 1. */
		pr_info("ID reg=0000 value=%02x%02x\n", data[0], data[1]);
		if (data[0] == 0xfa && data[1] == 0xd2)
			return 0;
	}
		return -ENODEV;
}
#endif
static int power_cycle(struct board *b, struct i2c_adapter *bus)
{
#ifdef MIEL_REAR
	static const enum cam_line order[] = { PDN, DVDD, AVDD, RESET };
	static const unsigned int delay_us[] = { 2100, 100, 2100, 12200 };
#else
	static const enum cam_line order[] = { AVDD, DVDD, RESET };
	static const unsigned int delay_us[] = { 1200, 1200, 4200 };
#endif
	int ret, err, i = 0;

	if (!i2c_check_functionality(bus, I2C_FUNC_I2C))
		return -EOPNOTSUPP;
	ret = claim_lines(b);
	if (ret)
		goto release;

	/* DOVDD уже включена дисплеем. GPIO8 только наблюдаем. */
	usleep_range(1000, 1500);
	while (i < ARRAY_SIZE(order)) {
		ret = ready(b);
		if (ret)
			goto off;
		ret = set_line(b, order[i++], true);
		if (ret)
			goto off;
		usleep_range(delay_us[i - 1], delay_us[i - 1] + 300);
	}
	ret = ready(b);
	if (!ret)
		ret = identify(b, bus);
	if (!ret)
		ret = grab(b, bus);
off:
	while (i) {
		err = set_line(b, order[--i], false);
		if (err)
			pr_err("cannot restore line %u (%d)\n", order[i], err);
		ret = ret ?: err;
		usleep_range(1200, 1700);
	}
release:
#ifdef MIEL_REAR
	err = release_lines(b);
#else
	release_lines(b);
	err = 0;
#endif
	return err ?: ret;
}

/* Временный сосед выключенного узла. Дочерние узлы Android не создаём. */
static int describe(struct of_changeset *cs, struct device_node *np)
{
	const u32 reg[] = { 0, CTRL, 0, 0x1000, 0, DMA_BASE, 0, 0x180 };
	const u32 irq[] = { 0, BUS_IRQ, 4 };
	int ret;

	ret = of_changeset_add_prop_string(cs, np, "compatible", "xiaomi,miel-semco-i2c");
	if (!ret)
		ret = of_changeset_add_prop_u32_array(cs, np, "reg", reg, ARRAY_SIZE(reg));
	if (!ret)
		ret = of_changeset_add_prop_u32_array(cs, np, "interrupts", irq, ARRAY_SIZE(irq));
	if (!ret)
		ret = of_changeset_add_prop_u32(cs, np, "clock-div", 1);
	if (!ret)
		ret = of_changeset_add_prop_u32(cs, np, "clock-frequency", 100000);
	return ret;
}

static int with_bus(struct board *b)
{
	struct clk_lookup *main, *dma;
	struct clk_hw *hw;
	struct of_changeset cs;
	struct device_node *np;
	struct i2c_adapter *bus;
	int ret, err;

	/* Частота уже задана загрузчиком и проверена. Общий PLL не трогаем. */
	hw = clk_hw_register_fixed_rate(NULL, "miel-frame-rate", NULL, 0, 124800000);
	if (IS_ERR(hw))
		return PTR_ERR(hw);
	main = clkdev_hw_create(hw, "main", BUS_NAME);
	dma = clkdev_hw_create(hw, "dma", BUS_NAME);
	if (!main || !dma) {
		ret = -ENOMEM;
		goto clocks;
	}
	of_changeset_init(&cs);
	np = of_changeset_create_node(&cs, of_root, NODE_NAME);
	if (!np) {
		ret = -ENOMEM;
		goto destroy;
	}
	ret = describe(&cs, np);
	if (ret)
		goto destroy;
	ret = of_changeset_apply(&cs);
	if (ret && of_node_check_flag(np, OF_DETACHED))
		goto destroy;
	if (!ret) {
		bus = of_get_i2c_adapter_by_node(np);
		if (bus) {
			pr_info("temporary adapter %s\n", bus->name);
			ret = power_cycle(b, bus);
			i2c_put_adapter(bus);
		} else {
			pr_err("adapter did not bind\n");
			ret = -ENXIO;
		}
	}
	err = of_changeset_revert(&cs);
	pr_info("bus cleanup=%d\n", err);
	ret = ret ?: err;
destroy:
	of_node_put(np);
	of_changeset_destroy(&cs);
clocks:
	if (main)
		clkdev_drop(main);
	if (dma)
		clkdev_drop(dma);
	clk_hw_unregister_fixed_rate(hw);
	return ret;
}
