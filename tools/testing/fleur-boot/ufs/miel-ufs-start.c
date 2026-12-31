// SPDX-License-Identifier: GPL-2.0-only
/* Отдельный режим RAM. Исходное дерево телефона на входе в LK не меняется. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>

#define REF_CLOCK 0x6d100001
#define REF_RESET 0x6d100002
#define REF_PHY   0x6d100003
#define ARRAY_PROP(set, node, key, a) \
	of_changeset_add_prop_u32_array(set, node, key, a, ARRAY_SIZE(a))
#define NAMES_PROP(set, node, key, a) \
	of_changeset_add_prop_string_array(set, node, key, a, ARRAY_SIZE(a))

static struct of_changeset changes[3];
static unsigned int done;
static bool ready;

/* При attach ядро считывает phandle из уже имеющихся свойств узла. */
static int set_ref(struct device_node *np, u32 ref)
{
	struct device_node *old __free(device_node) = of_find_node_by_phandle(ref);
	struct of_changeset props;
	int ret;

	if (old)
		return -EEXIST;
	of_changeset_init(&props);
	ret = of_changeset_add_prop_u32(&props, np, "phandle", ref);
	if (!ret)
		ret = of_changeset_apply(&props);
	of_changeset_destroy(&props);
	return ret;
}

static int prepare_infra(struct of_changeset *cs, struct device_node *soc)
{
	static const u32 reg[] = { 0, 0x10001000, 0, 0x1000 };
	static const u32 bits[] = {
		0x130, 15, 0x134, 15, 0, 0, 28,
		0x140, 7, 0x144, 7, 0, 0, 28,
		0x150, 21, 0x154, 21, 0, 0, 28,
	};
	struct device_node *infra __free(device_node) = NULL;
	struct device_node *clk __free(device_node) = NULL;
	struct device_node *rst __free(device_node) = NULL;
	struct platform_device *pdev;
	int ret;

	infra = of_changeset_create_node(cs, soc, "infracfg_ao@10001000");
	if (!infra)
		return -ENOMEM;
	clk = of_changeset_create_node(cs, infra, "ufs-clocks");
	rst = of_changeset_create_node(cs, infra, "reset-controller");
	if (!clk || !rst)
		return -ENOMEM;
	ret = set_ref(clk, REF_CLOCK);
	if (ret)
		return ret;
	ret = set_ref(rst, REF_RESET);
	if (ret)
		return ret;
	ret = of_changeset_add_prop_string(cs, infra, "compatible", "syscon");
	ret |= ARRAY_PROP(cs, infra, "reg", reg);
	ret |= of_changeset_add_prop_string(cs, clk, "compatible", "xiaomi,miel-ufs-clocks");
	ret |= of_changeset_add_prop_u32(cs, clk, "#clock-cells", 1);
	ret |= of_changeset_add_prop_string(cs, rst, "compatible", "ti,syscon-reset");
	ret |= of_changeset_add_prop_u32(cs, rst, "#reset-cells", 1);
	ret |= ARRAY_PROP(cs, rst, "ti,reset-bits", bits);
	if (ret)
		return ret;
	ret = of_changeset_apply(cs);
	if (ret)
		return ret;
	pdev = of_find_device_by_node(infra);
	if (!pdev)
		return -ENODEV;
	ret = of_platform_default_populate(infra, NULL, &pdev->dev);
	platform_device_put(pdev);
	return ret;
}

static int prepare_phy(struct of_changeset *cs, struct device_node *soc)
{
	static const u32 reg[] = { 0, 0x11cc0000, 0, 0xc000 };
	static const u32 clocks[] = { REF_CLOCK, 1, REF_CLOCK, 2 };
	static const char * const names[] = { "unipro", "mp" };
	struct device_node *np __free(device_node) = NULL;
	int ret;

	np = of_changeset_create_node(cs, soc, "ufs_mphy@11cc0000");
	if (!np)
		return -ENOMEM;
	ret = set_ref(np, REF_PHY);
	if (ret)
		return ret;
	ret = of_changeset_add_prop_string(cs, np, "compatible", "mediatek,mt8183-ufsphy");
	ret |= ARRAY_PROP(cs, np, "reg", reg);
	ret |= of_changeset_add_prop_u32(cs, np, "#phy-cells", 0);
	ret |= ARRAY_PROP(cs, np, "clocks", clocks);
	ret |= NAMES_PROP(cs, np, "clock-names", names);
	return ret ?: of_changeset_apply(cs);
}

static int prepare_hci(struct of_changeset *cs, struct device_node *soc)
{
	static const u32 reg[] = { 0, 0x11270000, 0, 0x2300 };
	static const u32 irq[] = { 0, 289, 4 };
	static const u32 clocks[] = {
		REF_CLOCK, 0, REF_CLOCK, 1, REF_CLOCK, 2, REF_CLOCK, 3,
	};
	static const u32 freq[8];
	static const char * const names[] = {
		"ufs0-clock", "ufs0-unipro-clk", "ufs0-mp-clk", "ufs0-aes-clk",
	};
	static const u32 resets[] = { REF_RESET, 0, REF_RESET, 1, REF_RESET, 2 };
	static const char * const reset_names[] = { "hci_rst", "unipro_rst", "crypto_rst" };
	struct device_node *np __free(device_node) = NULL;
	int ret;

	np = of_changeset_create_node(cs, soc, "ufshci@11270000");
	if (!np)
		return -ENOMEM;
	/* Реализация Half-HW из этой версии ядра. */
	ret = of_changeset_add_prop_string(cs, np, "compatible", "mediatek,mt6781-ufshci");
	ret |= ARRAY_PROP(cs, np, "reg", reg);
	ret |= ARRAY_PROP(cs, np, "interrupts", irq);
	ret |= ARRAY_PROP(cs, np, "clocks", clocks);
	ret |= ARRAY_PROP(cs, np, "freq-table-hz", freq);
	ret |= NAMES_PROP(cs, np, "clock-names", names);
	ret |= ARRAY_PROP(cs, np, "resets", resets);
	ret |= NAMES_PROP(cs, np, "reset-names", reset_names);
	ret |= of_changeset_add_prop_u32(cs, np, "phys", REF_PHY);
	ret |= of_changeset_add_prop_u32(cs, np, "lanes-per-direction", 1);
	ret |= of_changeset_add_prop_bool(cs, np, "mediatek,ufs-disable-mcq");
	return ret ?: of_changeset_apply(cs);
}

static int advance(const char *val, const struct kernel_param *kp)
{
	struct device_node *soc __free(device_node) = of_find_node_by_path("/soc");
	struct device_node *sd __free(device_node) = of_find_node_by_path("/soc/mmc@11240000");
	struct of_changeset *cs;
	unsigned int step;
	int ret;

	if (!ready || kstrtouint(val, 10, &step) || step != done + 1 ||
	    step > ARRAY_SIZE(changes))
		return -EINVAL;
	if (!soc || sd)
		return -EBUSY;
	/* Частично запущенный контроллер можно повторно проверять только после перезагрузки. */
	ready = false;
	cs = &changes[done];
	of_changeset_init(cs);
	if (step == 1)
		ret = prepare_infra(cs, soc);
	else if (step == 2)
		ret = prepare_phy(cs, soc);
	else
		ret = prepare_hci(cs, soc);
	if (!ret) {
		done++;
		ready = done < ARRAY_SIZE(changes);
	}
	return ret;
}

static const struct kernel_param_ops stage_ops = {
	.set = advance,
};
module_param_cb(stage, &stage_ops, NULL, 0200);

static int __init miel_service_init(void)
{
	static const char * const paths[] = {
		"/infracfg_ao@10001000", "/ufs_mphy@11cc0000", "/ufshci@11270000",
	};
	unsigned int i;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781") || !of_chosen ||
	    of_property_match_string(of_chosen, "xiaomi,miel-v9-root", "msdc1") != 0)
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(paths); i++) {
		struct device_node *np __free(device_node) = of_find_node_by_path(paths[i]);
		struct device_node *existing __free(device_node) = NULL;
		char path[64];

		snprintf(path, sizeof(path), "/soc%s", paths[i]);
		existing = of_find_node_by_path(path);
		if (!np || of_device_is_available(np) || existing)
			return -EBUSY;
	}
	ready = true;
	return 0;
}
module_init(miel_service_init);

MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel staged inventory from USB RAM service");
