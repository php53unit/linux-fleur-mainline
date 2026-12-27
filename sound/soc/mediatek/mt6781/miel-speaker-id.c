// SPDX-License-Identifier: GPL-2.0-only
// Проверка усилителя Miel без изменения его настроек.
#include <linux/clk-provider.h>
#include <linux/i2c.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/slab.h>

struct miel_i2c_clocks {
	void __iomem *top, *infra, *imp, *pll;
	struct clk_hw_onecell_data *data;
};

struct miel_i2c_clock {
	struct clk_hw hw;
	struct miel_i2c_clocks *regs;
	bool dma;
};

static bool miel_i2c_ready(struct miel_i2c_clocks *r)
{
	/* Контроллер использует уже включённые загрузчиком часы. */
	return ((readl(r->top + 0xa0) >> 24) & 3) == 3 &&
	       !(readl(r->infra + 0x94) & (BIT(18) | BIT(29))) &&
	       !(readl(r->imp + 0xe00) & BIT(6)) &&
	       (readl(r->pll + 0x240) & BIT(0));
}

static int miel_i2c_prepare(struct clk_hw *hw)
{
	struct miel_i2c_clock *c = container_of(hw, struct miel_i2c_clock, hw);

	return miel_i2c_ready(c->regs) ? 0 : -EIO;
}

static unsigned long miel_i2c_rate(struct clk_hw *hw, unsigned long parent)
{
	struct miel_i2c_clock *c = container_of(hw, struct miel_i2c_clock, hw);
	u32 val = readl(c->regs->pll + 0x244);

	/* DMA-драйвер не запрашивает частоту этого входа. */
	if (c->dma)
		return 0;
	return ((26000000ULL * (val & GENMASK(21, 0))) >>
		(15 + ((val >> 24) & 7))) / 20;
}

static const struct clk_ops miel_i2c_ops = {
	.prepare = miel_i2c_prepare,
	.recalc_rate = miel_i2c_rate,
};

static int miel_i2c_clocks_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct miel_i2c_clocks *r;
	const resource_size_t bases[] = { 0x10000000, 0x10001000,
					  0x11017000, 0x1000c000 };
	void __iomem **regs[4];
	int i, ret;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	r = devm_kzalloc(dev, sizeof(*r), GFP_KERNEL);
	if (!r)
		return -ENOMEM;
	regs[0] = &r->top;
	regs[1] = &r->infra;
	regs[2] = &r->imp;
	regs[3] = &r->pll;
	for (i = 0; i < ARRAY_SIZE(bases); i++) {
		struct resource *res = platform_get_resource(pdev, IORESOURCE_MEM, i);

		if (!res || res->start != bases[i] || resource_size(res) < 0x1000)
			return -EINVAL;
		/* Только чтение общих регистров, которыми владеет загрузчик. */
		*regs[i] = devm_ioremap(dev, res->start, resource_size(res));
		if (!*regs[i])
			return -ENOMEM;
	}
	if (!miel_i2c_ready(r))
		return dev_err_probe(dev, -EIO, "часы I2C6 не готовы\n");
	r->data = devm_kzalloc(dev, struct_size(r->data, hws, 2), GFP_KERNEL);
	if (!r->data)
		return -ENOMEM;
	r->data->num = 2;
	for (i = 0; i < 2; i++) {
		struct miel_i2c_clock *c;
		struct clk_init_data init = {
			.name = i ? "miel-i2c6-dma" : "miel-i2c6-main",
			.ops = &miel_i2c_ops,
		};

		c = devm_kzalloc(dev, sizeof(*c), GFP_KERNEL);
		if (!c)
			return -ENOMEM;
		c->regs = r;
		c->dma = i;
		c->hw.init = &init;
		ret = devm_clk_hw_register(dev, &c->hw);
		if (ret)
			return ret;
		r->data->hws[i] = &c->hw;
	}
	return devm_of_clk_add_hw_provider(dev, of_clk_hw_onecell_get, r->data);
}

static const struct of_device_id miel_i2c_clock_match[] = {
	{ .compatible = "xiaomi,miel-i2c6-clock-handoff" }, {}
};
MODULE_DEVICE_TABLE(of, miel_i2c_clock_match);

static struct platform_driver miel_i2c_clock_driver = {
	.probe = miel_i2c_clocks_probe,
	.driver = {
		.name = "miel-i2c6-clocks",
		.of_match_table = miel_i2c_clock_match,
	},
};

module_platform_driver(miel_i2c_clock_driver);
MODULE_LICENSE("GPL");
