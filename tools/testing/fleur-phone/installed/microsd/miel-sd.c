// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/delay.h>
#include <linux/of.h>
#include <linux/io.h>
#include "../../pwrap/miel-pwrap.h"
#include "../../pwrap/board.h"

static bool match(u32 addr, u32 mask, u32 expected)
{
	void __iomem *p = ioremap(addr, 4);
	u32 v;

	if (!p)
		return false;
	v = readl(p);
	iounmap(p);
	if ((v & mask) == expected)
		return true;
	pr_warn("miel-sd: unexpected %08x=%08x\n", addr, v);
	return false;
}

static bool boot_state(void)
{
	// Источник MSDCPLL/2, обе линии тактирования и шесть выводов оставлены LK.
	return match(0x10000070, 0x870000, 0x10000) &&
	       match(0x10001094, BIT(4) | BIT(16), 0) &&
	       match(0x100010c8, BIT(1) | BIT(10), 0) &&
	       match(0x1000c260, 1, 1) &&
	       match(0x1000c264, 0x073fffff, 0x031d89d8) &&
	       match(0x1000c26c, 3, 1) &&
	       match(0x100053a0, 0x77700000, 0x11100000) &&
	       match(0x100053b0, 0x777, 0x111) &&
	       match(0x10002410, 63, 63) && match(0x10002480, 63, 63) &&
	       match(0x10005310, 0x70, 0) && match(0x10005200, BIT(9), BIT(9));
}

#include <linux/clk-provider.h>
#include <linux/clkdev.h>
#include <linux/platform_device.h>
#include <linux/regulator/machine.h>
#include <linux/regulator/fixed.h>

#define HOST "11240000.mmc"
static struct of_changeset cs;
static struct regulator_consumer_supply supplies[] = {
	REGULATOR_SUPPLY("vmmc", HOST),
};
static struct regulator_init_data fixed = {
	.constraints.always_on = 1,
	.num_consumer_supplies = ARRAY_SIZE(supplies),
	.consumer_supplies = supplies,
};
static struct fixed_voltage_config config = {
	.supply_name = "miel-vmch",
	.microvolts = 3000000,
	.enabled_at_boot = 1,
	.init_data = &fixed,
};

// Временное описание только внешнего слота. LK по-прежнему видит своё дерево.
static int prepare_node(struct device_node *soc)
{
	static const u32 reg[] = { 0, 0x11240000, 0, 4096, 0, 0x11c90000, 0, 4096 };
	static const u32 irq[] = { 0, 101, 4 };
	static const char * const pins[] = { "default", "state_uhs" };
	static const char * const flags[] = {
		"no-1-8-v", "no-mmc", "no-sdio", "disable-wp", "non-removable",
		"pinctrl-0", "pinctrl-1",
	};
	struct device_node *np;
	int i, ret;

	of_changeset_init(&cs);
	np = of_changeset_create_node(&cs, soc, "mmc@11240000");
	if (!np)
		return -ENOMEM;
	ret = of_changeset_add_prop_string(&cs, np, "compatible", "mediatek,mt8183-mmc");
	ret |= of_changeset_add_prop_u32_array(&cs, np, "reg", reg, ARRAY_SIZE(reg));
	ret |= of_changeset_add_prop_u32_array(&cs, np, "interrupts", irq, ARRAY_SIZE(irq));
	ret |= of_changeset_add_prop_u32(&cs, np, "bus-width", 4);
	ret |= of_changeset_add_prop_u32(&cs, np, "max-frequency", 12000000);
	ret |= of_changeset_add_prop_string_array(&cs, np, "pinctrl-names", pins, 2);
	for (i = 0; i < ARRAY_SIZE(flags); i++)
		ret |= of_changeset_add_prop_bool(&cs, np, flags[i]);
	of_node_put(np);
	return ret;
}

static int pull_sd(void)
{
	void __iomem *p = ioremap(0x10002400, 0x100);
	const u32 pull[] = { 1, 0, 63 };
	u32 old[3];
	int i;

	if (!p)
		return -ENOMEM;
	// 50 кОм вниз на CLK, вверх на CMD и DAT. Остальные выводы не меняем.
	for (i = 0; i < 3; i++) {
		void __iomem *r = p + 0x30 + i * 0x10;

		old[i] = readl(r);
		writel((old[i] & ~63U) | pull[i], r);
		if ((readl(r) & 63) != pull[i]) {
			for (; i >= 0; i--)
				writel(old[i], p + 0x30 + i * 0x10);
			iounmap(p);
			return -EIO;
		}
	}
	iounmap(p);
	return 0;
}

static int __init miel_sd_init(void)
{
	struct device_node *soc;
	struct platform_device *supply;
	struct clk *src;
	int ret;

	if (!is_miel() || of_find_node_by_path("/soc/mmc@11240000"))
		return -ENODEV;
	soc = of_find_node_by_path("/soc");
	if (!soc)
		return -ENODEV;
	ret = prepare_node(soc);
	of_node_put(soc);
	if (!ret)
		ret = boot_state() ? miel_pwrap_sd() : -ENODEV;
	if (!ret && !match(0x11240000, BIT(7), BIT(7)))
		ret = -EIO;
	if (!ret)
		ret = pull_sd();
	if (ret) {
		of_changeset_destroy(&cs);
		return ret;
	}

	// PLL проверен в boot_state. HCLK используется как разрешение, CQE выключен.
	src = clk_register_fixed_rate(NULL, "miel-msdc1", NULL, 0, 192000000);
	if (IS_ERR(src))
		return PTR_ERR(src);
	if (!clkdev_create(src, "source", HOST) || !clkdev_create(src, "hclk", HOST))
		return -ENOMEM;
	supply = platform_device_register_data(NULL, "reg-fixed-voltage",
					      PLATFORM_DEVID_AUTO, &config, sizeof(config));
	if (IS_ERR(supply))
		return PTR_ERR(supply);

	// После регистрации регулятор хранит адреса из этого модуля до перезагрузки.
	ret = of_changeset_apply(&cs);
	pr_info("miel-sd: MSDC1 attach=%d, 3V legacy SD only\n", ret);
	return 0;
}
module_init(miel_sd_init);
MODULE_DESCRIPTION("Miel MT6781 MSDC1 handoff");
MODULE_LICENSE("GPL");
