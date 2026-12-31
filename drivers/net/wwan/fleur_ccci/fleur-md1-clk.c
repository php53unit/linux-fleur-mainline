// SPDX-License-Identifier: GPL-2.0-only
/* Только часы MD1. Регистры принадлежат общей карте INFRA_AO. */
#include <linux/bitops.h>
#include <linux/clk-provider.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/mfd/syscon.h>
#include <linux/of.h>
#include <linux/regmap.h>
#include <linux/slab.h>
#include <linux/string.h>
#include "fleur-md1-clk.h"

struct md1_gate_desc {
	const char *consumer;
	const char *name;
	const char *parent;
	u32 set, clear, status;
	u8 bit;
};

/* Номера банков и битов соответствуют clk-mt6781 производителя. */
static const struct md1_gate_desc md1_gates[] = {
	{ "infra-dpmaif-clk", "fleur-md1-dpmaif", "fleur_md1_dpmaif_sel", 0xc0, 0xc4, 0xc8, 26 },
	{ "infra-ccif-ap", "fleur-md1-ccif-ap", "fleur_md1_axi_sel", 0x88, 0x8c, 0x94, 23 },
	{ "infra-ccif-md", "fleur-md1-ccif-md", "fleur_md1_axi_sel", 0x88, 0x8c, 0x94, 26 },
	{ "infra-ccif1-ap", "fleur-md1-ccif1-ap", "fleur_md1_axi_sel", 0x88, 0x8c, 0x94, 12 },
	{ "infra-ccif1-md", "fleur-md1-ccif1-md", "fleur_md1_axi_sel", 0x88, 0x8c, 0x94, 13 },
	{ "infra-ccif2-ap", "fleur-md1-ccif2-ap", "fleur_md1_axi_sel", 0xc0, 0xc4, 0xc8, 18 },
	{ "infra-ccif2-md", "fleur-md1-ccif2-md", "fleur_md1_axi_sel", 0xc0, 0xc4, 0xc8, 19 },
	{ "infra-ccif4-md", "fleur-md1-ccif4-md", "fleur_md1_axi_sel", 0xc0, 0xc4, 0xc8, 25 },
};

struct md1_gate {
	struct clk_hw hw;
	struct regmap *map;
	const struct md1_gate_desc *desc;
};

static int md1_gate_enable(struct clk_hw *hw)
{
	struct md1_gate *gate = container_of(hw, struct md1_gate, hw);

	return regmap_write(gate->map, gate->desc->clear, BIT(gate->desc->bit));
}

static void md1_gate_disable(struct clk_hw *hw)
{
	struct md1_gate *gate = container_of(hw, struct md1_gate, hw);

	if (regmap_write(gate->map, gate->desc->set, BIT(gate->desc->bit)))
		pr_err("fleur-md1: cannot disable %s\n", gate->desc->name);
}

static int md1_gate_is_enabled(struct clk_hw *hw)
{
	struct md1_gate *gate = container_of(hw, struct md1_gate, hw);
	u32 value;

	if (regmap_read(gate->map, gate->desc->status, &value))
		return 0;
	return !(value & BIT(gate->desc->bit));
}

static const struct clk_ops md1_gate_ops = {
	.enable = md1_gate_enable,
	.disable = md1_gate_disable,
	.is_enabled = md1_gate_is_enabled,
};

/* Наличие одного mux недостаточно, если выбранный источник не зарегистрирован. */
static bool md1_gate_has_root(struct clk_hw *hw)
{
	int depth;

	for (depth = 0; hw && depth < 8; depth++, hw = clk_hw_get_parent(hw))
		if (!strcmp(clk_hw_get_name(hw), "clk26m"))
			return clk_hw_get_rate(hw) != 0;
	return false;
}

struct clk *fleur_md1_get_gate(struct device *dev, const char *name)
{
	const struct md1_gate_desc *desc = NULL;
	struct device_node *node;
	struct clk_init_data init = {};
	struct md1_gate *gate;
	struct regmap *map;
	int i, ret;

	if (!of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return ERR_PTR(-ENODEV);
	for (i = 0; i < ARRAY_SIZE(md1_gates); i++)
		if (!strcmp(name, md1_gates[i].consumer)) {
			desc = &md1_gates[i];
			break;
		}
	if (!desc)
		return ERR_PTR(-ENOENT);
	node = of_find_compatible_node(NULL, NULL, "mediatek,infracfg_ao");
	if (!node)
		return ERR_PTR(-ENODEV);
	map = syscon_node_to_regmap(node);
	of_node_put(node);
	if (IS_ERR(map))
		return ERR_CAST(map);
	gate = devm_kzalloc(dev, sizeof(*gate), GFP_KERNEL);
	if (!gate)
		return ERR_PTR(-ENOMEM);
	gate->map = map;
	gate->desc = desc;
	init.name = desc->name;
	init.ops = &md1_gate_ops;
	init.parent_names = &desc->parent;
	init.num_parents = 1;
	gate->hw.init = &init;
	ret = devm_clk_hw_register(dev, &gate->hw);
	if (ret)
		return ERR_PTR(ret);
	/* Без штатного родителя нельзя включать даже отдельный шлюз. */
	if (!md1_gate_has_root(&gate->hw))
		return ERR_PTR(-EPROBE_DEFER);
	return devm_clk_hw_get_clk(dev, &gate->hw, name);
}
