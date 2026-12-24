// SPDX-License-Identifier: GPL-2.0-only
/* Пассивное описание родительских часов MT6781. PLL и селекторы не меняются. */
#include <linux/clk-provider.h>
#include <linux/module.h>
#include <linux/io.h>
#include <linux/of_address.h>
#include <linux/slab.h>

struct fleur_pll {
	struct clk_hw hw;
	void __iomem *base;
	u32 con, pwr;
};

static int fleur_pll_enabled(struct clk_hw *hw)
{
	struct fleur_pll *pll = container_of(hw, struct fleur_pll, hw);

	return (readl(pll->base + pll->con) & BIT(0)) &&
	       (readl(pll->base + pll->pwr) & (BIT(0) | BIT(1))) == BIT(0);
}

static int fleur_pll_enable(struct clk_hw *hw)
{
	return fleur_pll_enabled(hw) ? 0 : -EIO;
}

static unsigned long fleur_pll_rate(struct clk_hw *hw, unsigned long parent)
{
	struct fleur_pll *pll = container_of(hw, struct fleur_pll, hw);
	u32 val = readl(pll->base + pll->con + 4);
	u64 rate = (u64)parent * (val & GENMASK(21, 0));
	u32 div = 1U << ((val >> 24) & 7);

	/* 22 бита PCW, 8 целых битов согласно MT6781. */
	return DIV_ROUND_UP_ULL(DIV_ROUND_UP_ULL(rate, 1U << 14), div);
}

static const struct clk_ops fleur_pll_ops = {
	.enable = fleur_pll_enable,
	.is_enabled = fleur_pll_enabled,
	.recalc_rate = fleur_pll_rate,
};

static struct fleur_pll plls[] = {
	{ .con = 0x230, .pwr = 0x23c },
	{ .con = 0x240, .pwr = 0x24c },
};
static const char * const pll_names[] = { "fleur_md1_mainpll", "fleur_md1_univ2pll" };
static const char * const axi_parents[] = {
	"clk26m", "fleur_md1_mainpll_d7", "fleur_md1_mainpll_d2_d4", "fleur_md1_univpll_d7",
};
static const char * const dpmaif_parents[] = {
	"clk26m", "fleur_md1_univpll_d2_d2", "fleur_md1_mainpll_d3", "fleur_md1_mainpll_d2_d2",
	"fleur_md1_univpll_d3_d2",
};
static const struct {
	const char *name, *parent;
	unsigned int div;
} factors[] = {
	{ "fleur_md1_mainpll_d2", "fleur_md1_mainpll", 2 },
	{ "fleur_md1_mainpll_d2_d2", "fleur_md1_mainpll_d2", 2 },
	{ "fleur_md1_mainpll_d2_d4", "fleur_md1_mainpll_d2", 4 },
	{ "fleur_md1_mainpll_d3", "fleur_md1_mainpll", 3 },
	{ "fleur_md1_mainpll_d7", "fleur_md1_mainpll", 7 },
	{ "fleur_md1_univpll", "fleur_md1_univ2pll", 2 },
	{ "fleur_md1_univpll_d2", "fleur_md1_univpll", 2 },
	{ "fleur_md1_univpll_d2_d2", "fleur_md1_univpll_d2", 2 },
	{ "fleur_md1_univpll_d3", "fleur_md1_univpll", 3 },
	{ "fleur_md1_univpll_d3_d2", "fleur_md1_univpll_d3", 2 },
	{ "fleur_md1_univpll_d7", "fleur_md1_univpll", 7 },
};


/* Регистрация читает PLL и селекторы. Их частоты и питание не меняются. */
static struct clk_hw *registered[ARRAY_SIZE(plls) + ARRAY_SIZE(factors) + 2];
static void __iomem *ap, *top;
static int count;

static void fleur_md1_parents_cleanup(void)
{
	while (count > ARRAY_SIZE(plls) + ARRAY_SIZE(factors))
		clk_hw_unregister_mux(registered[--count]);
	while (count > ARRAY_SIZE(plls))
		clk_hw_unregister_fixed_factor(registered[--count]);
	while (count)
		clk_hw_unregister(registered[--count]);
	if (top)
		iounmap(top);
	if (ap)
		iounmap(ap);
	top = NULL;
	ap = NULL;
}

static int __init fleur_md1_parents_init(void)
{
	struct device_node *node;
	int i, ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	node = of_find_compatible_node(NULL, NULL, "mediatek,apmixed");
	if (!node)
		return -ENODEV;
	ap = of_iomap(node, 0);
	of_node_put(node);
	if (!ap)
		return -ENOMEM;
	node = of_find_compatible_node(NULL, NULL, "mediatek,mt6781-disp-topckgen");
	if (!node) {
		ret = -ENODEV;
		goto fail;
	}
	top = of_iomap(node, 0);
	of_node_put(node);
	if (!top) {
		ret = -ENOMEM;
		goto fail;
	}
	for (i = 0; i < ARRAY_SIZE(plls); i++) {
		static const char * const parent = "clk26m";
		struct clk_init_data init = {
			.name = pll_names[i], .ops = &fleur_pll_ops,
			.parent_names = &parent, .num_parents = 1,
			.flags = CLK_GET_RATE_NOCACHE,
		};

		plls[i].base = ap;
		plls[i].hw.init = &init;
		ret = clk_hw_register(NULL, &plls[i].hw);
		if (ret)
			goto fail;
		registered[count++] = &plls[i].hw;
	}
	for (i = 0; i < ARRAY_SIZE(factors); i++) {
		struct clk_hw *hw = clk_hw_register_fixed_factor(NULL,
			factors[i].name, factors[i].parent, CLK_GET_RATE_NOCACHE,
			1, factors[i].div);

		if (IS_ERR(hw)) {
			ret = PTR_ERR(hw);
			goto fail;
		}
		registered[count++] = hw;
	}
	registered[count] = clk_hw_register_mux(NULL, "fleur_md1_axi_sel",
		axi_parents, ARRAY_SIZE(axi_parents), CLK_GET_RATE_NOCACHE,
		top + 0x40, 0, 2, CLK_MUX_READ_ONLY, NULL);
	if (IS_ERR(registered[count])) {
		ret = PTR_ERR(registered[count]);
		goto fail;
	}
	count++;
	registered[count] = clk_hw_register_mux(NULL, "fleur_md1_dpmaif_sel",
		dpmaif_parents, ARRAY_SIZE(dpmaif_parents), CLK_GET_RATE_NOCACHE,
		top + 0xe0, 0, 3, CLK_MUX_READ_ONLY, NULL);
	if (IS_ERR(registered[count])) {
		ret = PTR_ERR(registered[count]);
		goto fail;
	}
	count++;
	return 0;
fail:
	fleur_md1_parents_cleanup();
	return ret;
}

static void __exit fleur_md1_parents_exit(void)
{
	fleur_md1_parents_cleanup();
}
module_init(fleur_md1_parents_init);
module_exit(fleur_md1_parents_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Пассивные родительские часы MD1 MT6781");
