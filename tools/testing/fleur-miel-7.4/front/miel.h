/* SPDX-License-Identifier: GPL-2.0-only */
#define CTRL 0x11011000
#define DMA_BASE 0x10200580
#define BUS_IRQ 109
#define NODE_NAME "mielcam@11011000"
#define BUS_NAME "11011000.mielcam"

static const unsigned int pins[] = { 18, 23, 98 };

struct board {
	void __iomem *top, *pll, *infra, *imp, *gpio;
	struct gpio_device *chip;
	struct gpio_desc *desc[N_LINES];
	int base;
	int held;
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
	    (readl(b->top + 0x40) & GENMASK(26, 24)) != BIT(24) ||
	    (readl(b->top + 0xa0) & GENMASK(25, 24)) != GENMASK(25, 24) ||
	    (readl(b->infra + 0x94) & (BIT(18) | BIT(29))) ||
	    (readl(b->imp + 0xe00) & BIT(4)))
		return -EIO;
	if (mode(b, 140) != 1 || mode(b, 152) != 1 || mode(b, 153) != 1 ||
	    !bit_at(b, 0x200, 152) || !bit_at(b, 0x200, 153))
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
	np = of_find_node_by_path("/i2c4@11011000");
	if (!np)
		return -ENODEV;
	valid = !of_device_is_available(np) && !of_node_check_flag(np, OF_POPULATED) &&
		!of_property_read_u32_array(np, "reg", reg, ARRAY_SIZE(reg)) &&
		reg[1] == CTRL && reg[5] == DMA_BASE &&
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
	pr_info("display=%d modes=%d/%d/%d PLL=%08x CAMTG=%u IMP4-off=%d\n",
		display_on(b), mode(b, 140), mode(b, 152), mode(b, 153),
		readl(b->pll + 0x244), (readl(b->top + 0x40) >> 24) & 7,
		!!(readl(b->imp + 0xe00) & BIT(4)));
	return b->base < 0 ? -ENODEV : 0;
}

static int claim_lines(struct board *b)
{
	int i, ret;

	for (i = 0; i < N_LINES; ++i) {
		unsigned int p = pins[i];

		if (mode(b, p) || !bit_at(b, 0, p) ||
		    bit_at(b, 0x100, p) || bit_at(b, 0x200, p))
			return -EBUSY;
		b->desc[i] = gpio_device_get_desc(b->chip, p);
		if (IS_ERR(b->desc[i]))
			return PTR_ERR(b->desc[i]);
		ret = gpio_request(b->base + p, "miel-id");
		if (ret)
			return ret;
		b->held++;
		if (gpiod_get_direction(b->desc[i]) || gpiod_get_raw_value_cansleep(b->desc[i]))
			return -EBUSY;
	}
	return 0;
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

static void release_lines(struct board *b)
{
	while (b->held)
		gpio_free(b->base + pins[--b->held]);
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
