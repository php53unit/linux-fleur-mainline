/* SPDX-License-Identifier: GPL-2.0-only */
#define CTRL 0x11005000
#define DMA_BASE 0x10200a80
#define BUS_IRQ 111
#define NODE_NAME "mielcam@11005000"
#define BUS_NAME "11005000.mielcam"

static const unsigned int pins[] = { 20, 3, 167, 29 };

struct board {
	void __iomem *top, *pll, *infra, *imp, *gpio;
	struct gpio_device *chip;
	struct gpio_desc *desc[N_LINES];
	int base;
	int held;
	bool output;
};

static int mode(struct board *b, int pin)
{
	return (readl(b->gpio + 0x300 + (pin / 8) * 16) >> ((pin % 8) * 4)) & 15;
}

static bool bit_at(struct board *b, int offset, int pin)
{
	return !!(readl(b->gpio + offset + (pin / 32) * 16) & BIT(pin % 32));
}

static bool display_on(struct board *b)
{
	/* Общая DOVDD, сброс и VCI дисплея. Состояние читаем, не меняя владельца. */
	return !mode(b, 8) && bit_at(b, 0, 8) && bit_at(b, 0x100, 8) &&
	       bit_at(b, 0x200, 8) && bit_at(b, 0x100, 99) && bit_at(b, 0x100, 166);
}

static int ready(struct board *b)
{
	if (!display_on(b))
		return -EHOSTDOWN;
	if (!(readl(b->pll + 0x240) & 1) ||
	    (readl(b->pll + 0x244) & 0x073fffff) != 0x180000 ||
	    (readl(b->pll + 8) & GENMASK(31, 29)) != GENMASK(31, 29) ||
	    (readl(b->top + 0x50) & (BIT(7) | GENMASK(2, 0))) != 1 ||
	    (readl(b->top + 0xa0) & GENMASK(25, 24)) != GENMASK(25, 24) ||
	    (readl(b->infra + 0x94) & (BIT(18) | BIT(29))) ||
	    (readl(b->imp + 0xe00) & BIT(8)))
		return -EIO;
	if (mode(b, 141) != 1 || mode(b, 160) != 1 || mode(b, 161) != 1 ||
	    !bit_at(b, 0x200, 160) || !bit_at(b, 0x200, 161))
		return -EBUSY;
	return 0;
}

static int setup(struct board *b)
{
	struct device_node *np;
	u32 reg[8], irq[3];
	bool valid;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	np = of_find_node_by_path("/i2c8@11005000");
	if (!np)
		return -ENODEV;
	valid = !of_device_is_available(np) && !of_node_check_flag(np, OF_POPULATED) &&
		!of_property_read_u32_array(np, "reg", reg, ARRAY_SIZE(reg)) &&
		!reg[0] && reg[1] == CTRL && !reg[2] && reg[3] == 0x1000 &&
		!reg[4] && reg[5] == DMA_BASE && !reg[6] && reg[7] == 0x180 &&
		!of_property_read_u32_array(np, "interrupts", irq, ARRAY_SIZE(irq)) &&
		irq[0] == 0 && irq[1] == BUS_IRQ && irq[2] == 4;
	of_node_put(np);
	if (!valid)
		return -EBUSY;
	b->top = ioremap(0x10000000, SZ_4K);
	b->infra = ioremap(0x10001000, SZ_4K);
	b->pll = ioremap(0x1000c000, SZ_4K);
	b->imp = ioremap(0x11017000, SZ_4K);
	b->gpio = ioremap(0x10005000, SZ_4K);
	if (!b->top || !b->infra || !b->pll || !b->imp || !b->gpio)
		return -ENOMEM;
	b->chip = gpio_device_find_by_label("pinctrl_paris");
	if (!b->chip)
		return -ENODEV;
	b->base = gpio_device_get_base(b->chip);
	pr_info("display=%d modes=%d/%d/%d PLL=%08x CAMTG=%u IMP8-off=%d\n",
		display_on(b), mode(b, 141), mode(b, 160), mode(b, 161),
		readl(b->pll + 0x244), readl(b->top + 0x50) & 7,
		!!(readl(b->imp + 0xe00) & BIT(8)));
	return b->base < 0 ? -ENODEV : 0;
}

static int claim_lines(struct board *b)
{
	int i, ret;

	for (i = 0; i < N_LINES; ++i) {
		unsigned int p = pins[i];

		if (mode(b, p) || bit_at(b, 0, p) != (i != PDN) ||
		    bit_at(b, 0x100, p) || bit_at(b, 0x200, p))
			return -EBUSY;
		b->desc[i] = gpio_device_get_desc(b->chip, p);
		if (IS_ERR(b->desc[i]))
			return PTR_ERR(b->desc[i]);
		ret = gpio_request(b->base + p, "miel-rear");
		if (ret)
			return ret;
		b->held++;
		if (gpiod_get_direction(b->desc[i]) != (i == PDN) ||
		    gpiod_get_raw_value_cansleep(b->desc[i]))
			return -EBUSY;
	}
	/* Только PDN исходно является входом. Сначала выставляем нулевой уровень. */
	b->output = true;
	ret = gpiod_direction_output_raw(b->desc[PDN], 0);
	if (ret)
		return ret;
	return bit_at(b, 0, pins[PDN]) && !bit_at(b, 0x200, pins[PDN]) ? 0 : -EIO;
}

static int set_line(struct board *b, enum cam_line line, bool on)
{
	int ret, level;

	ret = gpiod_set_raw_value_cansleep(b->desc[line], on);
	usleep_range(50, 100);
	level = gpiod_get_raw_value_cansleep(b->desc[line]);
	pr_info("GPIO%u target=%u read=%d rc=%d\n", pins[line], on, level, ret);
	if (ret)
		return ret;
	return level == on && bit_at(b, 0x100, pins[line]) == on ? 0 : -EIO;
}

static int release_lines(struct board *b)
{
	int ret = 0;

	if (b->output) {
		ret = gpiod_direction_input(b->desc[PDN]);
		if (bit_at(b, 0, pins[PDN]) || bit_at(b, 0x100, pins[PDN]) ||
		    bit_at(b, 0x200, pins[PDN]))
			ret = ret ?: -EIO;
		pr_info("GPIO29 restore input rc=%d\n", ret);
	}
	while (b->held)
		gpio_free(b->base + pins[--b->held]);
	return ret;
}

static void finish(struct board *b)
{
	if (b->chip)
		gpio_device_put(b->chip);
	if (b->gpio)
		iounmap(b->gpio);
	if (b->imp)
		iounmap(b->imp);
	if (b->pll)
		iounmap(b->pll);
	if (b->infra)
		iounmap(b->infra);
	if (b->top)
		iounmap(b->top);
}
