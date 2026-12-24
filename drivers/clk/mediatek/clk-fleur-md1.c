// SPDX-License-Identifier: GPL-2.0-only
/* Пассивное описание родительских часов MT6781. PLL и селекторы не меняются. */
#include <linux/clk-provider.h>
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
static const char * const pll_names[] = { "mainpll", "univ2pll" };
static const char * const axi_parents[] = {
	"clk26m", "mainpll_d7", "mainpll_d2_d4", "univpll_d7",
};
static const char * const dpmaif_parents[] = {
	"clk26m", "univpll_d2_d2", "mainpll_d3", "mainpll_d2_d2",
	"univpll_d3_d2",
};
static const struct {
	const char *name, *parent;
	unsigned int div;
} factors[] = {
	{ "mainpll_d2", "mainpll", 2 },
	{ "mainpll_d2_d2", "mainpll_d2", 2 },
	{ "mainpll_d2_d4", "mainpll_d2", 4 },
	{ "mainpll_d3", "mainpll", 3 },
	{ "mainpll_d7", "mainpll", 7 },
	{ "univpll", "univ2pll", 2 },
	{ "univpll_d2", "univpll", 2 },
	{ "univpll_d2_d2", "univpll_d2", 2 },
	{ "univpll_d3", "univpll", 3 },
	{ "univpll_d3_d2", "univpll_d3", 2 },
	{ "univpll_d7", "univpll", 7 },
};

/* Регистрация выполняется один раз до probe. При ошибке всё снимается. */
static int __init fleur_md1_parents_init(void)
{
	struct device_node *node;
	struct clk_hw *registered[ARRAY_SIZE(plls) + ARRAY_SIZE(factors) + 2];
	void __iomem *ap, *top;
	int n = 0, i, ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return 0;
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
		goto out_ap;
	}
	top = of_iomap(node, 0);
	of_node_put(node);
	if (!top) {
		ret = -ENOMEM;
		goto out_ap;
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
			goto unwind;
		registered[n++] = &plls[i].hw;
	}
	for (i = 0; i < ARRAY_SIZE(factors); i++) {
		struct clk_hw *hw = clk_hw_register_fixed_factor(NULL,
			factors[i].name, factors[i].parent, CLK_GET_RATE_NOCACHE,
			1, factors[i].div);

		if (IS_ERR(hw)) {
			ret = PTR_ERR(hw);
			goto unwind;
		}
		registered[n++] = hw;
	}
	registered[n] = clk_hw_register_mux(NULL, "axi_sel", axi_parents,
		ARRAY_SIZE(axi_parents), CLK_GET_RATE_NOCACHE, top + 0x40,
		0, 2, CLK_MUX_READ_ONLY, NULL);
	if (IS_ERR(registered[n])) {
		ret = PTR_ERR(registered[n]);
		goto unwind;
	}
	n++;
	registered[n] = clk_hw_register_mux(NULL, "dpmaif_sel", dpmaif_parents,
		ARRAY_SIZE(dpmaif_parents), CLK_GET_RATE_NOCACHE, top + 0xe0,
		0, 3, CLK_MUX_READ_ONLY, NULL);
	if (IS_ERR(registered[n])) {
		ret = PTR_ERR(registered[n]);
		goto unwind;
	}
	return 0;

unwind:
	/* У каждого типа собственная функция удаления. */
	while (n > ARRAY_SIZE(plls) + ARRAY_SIZE(factors))
		clk_hw_unregister_mux(registered[--n]);
	while (n > ARRAY_SIZE(plls))
		clk_hw_unregister_fixed_factor(registered[--n]);
	while (n)
		clk_hw_unregister(registered[--n]);
	iounmap(top);
out_ap:
	iounmap(ap);
	return ret;
}
subsys_initcall(fleur_md1_parents_init);
