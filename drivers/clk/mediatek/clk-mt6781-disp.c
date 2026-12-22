// SPDX-License-Identifier: GPL-2.0-only
#include <linux/clk-provider.h>
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of_clk.h>
#include <linux/platform_device.h>

/* Сохраняем выбор загрузчика, пока остальные верхние часы не перенесены. */
static const char * const disp_parents[] = {
	"clk26m", "univpll_d3_d2", "mainpll_d5", "univpll_d5",
	"univpll_d2_d2", "mainpll_d3", "univpll_d3", "mainpll_d2",
	"mmpll_ck",
};

static struct clk_hw *mt6781_disp_get(struct of_phandle_args *args, void *data)
{
	if (args->args_count != 1 || args->args[0] != 43)
		return ERR_PTR(-ENOENT);
	return data;
}

static int mt6781_disp_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	void __iomem *base;
	struct resource *res;
	struct clk_hw *hw;

	res = platform_get_resource(pdev, IORESOURCE_MEM, 0);
	if (!res)
		return -EINVAL;

	/* TOPCKGEN уже зарезервирован модулем USB. Здесь читаем только DISP_SEL. */
	base = devm_ioremap(dev, res->start, resource_size(res));
	if (!base)
		return -ENOMEM;

	/* CK_CFG_10, поле DISP_SEL. */
	hw = devm_clk_hw_register_mux(dev, "disp_sel", disp_parents,
				     ARRAY_SIZE(disp_parents), 0, base + 0xe0,
				     16, 4, CLK_MUX_READ_ONLY, NULL);
	if (IS_ERR(hw))
		return PTR_ERR(hw);

	return devm_of_clk_add_hw_provider(dev, mt6781_disp_get, hw);
}

static const struct of_device_id mt6781_disp_of_match[] = {
	{ .compatible = "mediatek,mt6781-disp-topckgen" },
	{ }
};
MODULE_DEVICE_TABLE(of, mt6781_disp_of_match);

static struct platform_driver mt6781_disp_driver = {
	.probe = mt6781_disp_probe,
	.driver = {
		.name = "mt6781-disp-topckgen",
		.of_match_table = mt6781_disp_of_match,
	},
};
module_platform_driver(mt6781_disp_driver);
MODULE_LICENSE("GPL");
