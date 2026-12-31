// SPDX-License-Identifier: GPL-2.0-only
/* MT6781. Регистры CAMSYS доступны только при поднятом домене CAM.
 * Поэтому нет .is_enabled и чтения CG при обходе неиспользуемых часов.
 */
#include <linux/clk-provider.h>
#include <linux/iopoll.h>
#include <linux/platform_device.h>
#include <linux/module.h>
#include <linux/of.h>
#include "miel-cam-power.h"

struct cam_gate {
	struct clk_hw hw;
	void __iomem *cg, *spm, *top;
	u32 mask, saved;
};

static int cam_enable(struct clk_hw *hw)
{
	struct cam_gate *g = container_of(hw, struct cam_gate, hw);
	u32 v;

	if (!(readl(g->spm + 0x16c) & readl(g->spm + 0x170) & BIT(23)) ||
	    !miel_power_ready(readl(g->spm + 0x35c)) ||
	    (readl(g->top + 0xd0) & 0x8f00) != 0x100)
		return -EHOSTDOWN;
	g->saved = readl(g->cg) & g->mask;
	writel(g->saved, g->cg + 8);
	if (readl_poll_timeout_atomic(g->cg, v, !(v & g->mask), 1, 100)) {
		writel(g->saved, g->cg + 4);
		return -ETIMEDOUT;
	}
	return 0;
}

static void cam_disable(struct clk_hw *hw)
{
	struct cam_gate *g = container_of(hw, struct cam_gate, hw);

	writel(g->saved, g->cg + 4);
	readl(g->cg);
}

static const struct clk_ops cam_ops = {
	.enable = cam_enable,
	.disable = cam_disable,
};

static int cam_probe(struct platform_device *pdev)
{
	static const char * const names[] = {"miel_cam_bus", "miel_cam_rx"};
	static const u32 masks[] = {BIT(0) | BIT(6) | BIT(19),
				    BIT(7) | BIT(8) | GENMASK(12, 10)};
	struct device *dev = &pdev->dev;
	struct clk_hw_onecell_data *data;
	void __iomem *cg, *top, *spm;
	struct clk_hw *src;
	int i, ret;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	cg = devm_platform_ioremap_resource(pdev, 0);
	if (IS_ERR(cg))
		return PTR_ERR(cg);
	spm = devm_ioremap(dev, 0x10006000, SZ_4K);
	top = devm_ioremap(dev, 0x10000000, SZ_4K);
	data = devm_kzalloc(dev, struct_size(data, hws, ARRAY_SIZE(masks)), GFP_KERNEL);
	if (!data || !top || !spm)
		return -ENOMEM;
	/* Загрузчик уже выбрал MAINPLL/2. Не меняем общую PLL и TOPCKGEN. */
	src = devm_clk_hw_register_fixed_rate(dev, "miel_cam_sel", NULL, 0, 546000000);
	if (IS_ERR(src))
		return PTR_ERR(src);
	data->num = ARRAY_SIZE(masks);
	for (i = 0; i < data->num; ++i) {
		struct cam_gate *g = devm_kzalloc(dev, sizeof(*g), GFP_KERNEL);
		const struct clk_hw *parent = i ? data->hws[0] : src;
		struct clk_init_data init = {
			.name = names[i], .ops = &cam_ops, .flags = CLK_IGNORE_UNUSED,
			.parent_hws = &parent, .num_parents = 1,
		};

		if (!g)
			return -ENOMEM;
		g->cg = cg;
		g->spm = spm;
		g->top = top;
		g->mask = masks[i];
		g->hw.init = &init;
		ret = devm_clk_hw_register(dev, &g->hw);
		if (ret)
			return ret;
		data->hws[i] = &g->hw;
	}
	return devm_of_clk_add_hw_provider(dev, of_clk_hw_onecell_get, data);
}

static const struct of_device_id cam_ids[] = {
	{ .compatible = "xiaomi,miel-cam-clock" }, {}
};

static struct platform_driver cam_driver = {
	.probe = cam_probe,
	.driver = { .name = "miel-cam-clock", .of_match_table = cam_ids,
		    .suppress_bind_attrs = true },
};
builtin_platform_driver(cam_driver);
MODULE_DESCRIPTION("MT6781 CAM gates on Miel");
MODULE_LICENSE("GPL");
