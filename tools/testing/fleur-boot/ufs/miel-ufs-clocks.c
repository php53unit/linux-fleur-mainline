// SPDX-License-Identifier: GPL-2.0-only
/* Miel MT6781. Проверяем тактирование, оставленное загрузчиком. */
#include <linux/clk-provider.h>
#include <linux/mfd/syscon.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>

#define INFRA_CG2_STA 0xac
#define INFRA_CG3_STA 0xc8
#define UFS_GATES (BIT(30) | BIT(11) | BIT(13) | BIT(29))
#define UFS_AXI BIT(5)

struct miel_clk {
	struct clk_hw hw;
	struct regmap *infra;
};

static int miel_check_gates(struct regmap *infra)
{
	unsigned int cg2, cg3;
	int ret;

	ret = regmap_read(infra, INFRA_CG2_STA, &cg2);
	if (ret)
		return ret;
	ret = regmap_read(infra, INFRA_CG3_STA, &cg3);
	if (ret)
		return ret;

	/* У MT6781 единица в STA означает закрытый затвор. */
	if ((cg2 & UFS_GATES) || (cg3 & UFS_AXI)) {
		pr_err_ratelimited("miel-ufs: gated cg2=%#x axi=%#x\n",
				   (u32)(cg2 & UFS_GATES), (u32)(cg3 & UFS_AXI));
		return -EHOSTDOWN;
	}

	return 0;
}

static int miel_prepare(struct clk_hw *hw)
{
	struct miel_clk *clk = container_of(hw, struct miel_clk, hw);

	return miel_check_gates(clk->infra);
}

static const struct clk_ops miel_clk_ops = {
	.prepare = miel_prepare,
};

static int miel_ufs_probe(struct platform_device *pdev)
{
	static const char * const names[] = {
		"miel-ufs", "miel-unipro", "miel-mp", "miel-ufs-aes",
	};
	struct device *dev = &pdev->dev;
	struct clk_hw_onecell_data *data;
	struct regmap *infra;
	unsigned int i;
	int ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;

	infra = syscon_node_to_regmap(dev->of_node->parent);
	if (IS_ERR(infra))
		return PTR_ERR(infra);
	ret = miel_check_gates(infra);
	if (ret)
		return ret;

	data = devm_kzalloc(dev, struct_size(data, hws, ARRAY_SIZE(names)),
			    GFP_KERNEL);
	if (!data)
		return -ENOMEM;

	data->num = ARRAY_SIZE(names);
	for (i = 0; i < data->num; i++) {
		struct clk_init_data init = {
			.name = names[i],
			.ops = &miel_clk_ops,
		};
		struct miel_clk *clk;

		clk = devm_kzalloc(dev, sizeof(*clk), GFP_KERNEL);
		if (!clk)
			return -ENOMEM;
		clk->infra = infra;
		clk->hw.init = &init;
		ret = devm_clk_hw_register(dev, &clk->hw);
		if (ret)
			return ret;
		data->hws[i] = &clk->hw;
	}

	return devm_of_clk_add_hw_provider(dev, of_clk_hw_onecell_get, data);
}

static const struct of_device_id miel_match[] = {
	{ .compatible = "xiaomi,miel-ufs-clocks" },
	{}
};
MODULE_DEVICE_TABLE(of, miel_match);

static struct platform_driver miel_driver = {
	.probe = miel_ufs_probe,
	.driver = {
		.name = "miel-ufs-clocks",
		.of_match_table = miel_match,
		.suppress_bind_attrs = true,
	},
};
module_platform_driver(miel_driver);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel MT6781 UFS clock handoff checks");
