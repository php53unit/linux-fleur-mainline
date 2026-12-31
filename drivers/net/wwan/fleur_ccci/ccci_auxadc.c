/*
 * Copyright (C) 2019 MediaTek Inc.
 *
 * This program is free software; you can redistribute it and/or modify
 * it under the terms of the GNU General Public License version 2 as
 * published by the Free Software Foundation.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.
 * See http://www.gnu.org/licenses/gpl-2.0.html for more details.
 */

#include "fleur-ccci-init.h"
#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/iio/consumer.h>
#include <linux/iio/iio.h>
#include <linux/iopoll.h>
#include <linux/mfd/syscon.h>
#include <linux/module.h>
#include <linux/of_address.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/unaligned.h>

#define MD_CHANNEL	2
#define ADC_CON0	0x00
#define ADC_CON2	0x10
#define ADC_CON1	0x04
#define ADC_SET		0x08
#define ADC_CLR		0x0c
#define ADC_DAT2	0x1c
#define ADC_RDY		BIT(12)
#define ADC_MISC	0x94
#define ADC_PWR		BIT(14)
#define INFRA_SET	0x88
#define INFRA_CLR	0x8c
#define INFRA_STA	0x94
#define INFRA_ADC	BIT(10)
#define ADC_TRIM	106

static int adc_mv = -ENODATA;

int ccci_get_adc_num(void)
{
	return adc_mv < 0 ? adc_mv : MD_CHANNEL;
}

int ccci_get_adc_val(void)
{
	return adc_mv;
}

/* Два целочисленных деления в том же порядке, что в IIO MT6768. */
static int adc_voltage(int raw, u32 trim)
{
	int ge = 0, oe = 0, corrected;

	if (trim & BIT(20)) {
		ge = (int)((trim >> 10) & 1023) - 512;
		oe = (int)(trim & 1023) - 512;
	}
	corrected = (raw - oe) * 4096 / (4096 + ge);
	if (corrected < 0 || corrected > 4096)
		return -ERANGE;
	return corrected * 1500 / 4096;
}

/* На MT6768 проверяется RDY своего канала, без ожидания общего CON2. */
static int adc_sample(void __iomem *base, u32 trim)
{
	u32 misc = readl(base + ADC_MISC);
	u32 start = readl(base + ADC_CON1) & BIT(MD_CHANNEL);
	u32 data, now;
	int ret = -EIO;

	/* После LK у выключенного АЦП может остаться CON1[2] без RDY.
	 * Активный запрос и автоматическую выборку не прерываем. */
	if ((readl(base + ADC_CON0) & BIT(MD_CHANNEL)) ||
	    (readl(base + ADC_CON2) & BIT(0)) ||
	    (start && (misc & ADC_PWR) && !(readl(base + ADC_DAT2) & ADC_RDY)))
		return -EBUSY;
	if (!(misc & ADC_PWR)) {
		writel(misc | ADC_PWR, base + ADC_MISC);
		if (!(readl(base + ADC_MISC) & ADC_PWR))
			goto restore_power;
	}
	usleep_range(1000, 1500);
	writel(BIT(MD_CHANNEL), base + ADC_CLR);
	ret = readl_poll_timeout(base + ADC_DAT2, data, !(data & ADC_RDY),
				 1000, 10000);
	if (ret)
		goto restore_channel;

	writel(BIT(MD_CHANNEL), base + ADC_SET);
	udelay(25);
	ret = readl_poll_timeout(base + ADC_DAT2, data, data & ADC_RDY,
				 1000, 10000);
	if (!ret)
		ret = adc_voltage(data & 0xfff, trim);

restore_channel:
	if ((readl(base + ADC_CON1) & BIT(MD_CHANNEL)) != start)
		writel(BIT(MD_CHANNEL), base + (start ? ADC_SET : ADC_CLR));
	if ((readl(base + ADC_CON1) & BIT(MD_CHANNEL)) != start)
		ret = -EIO;
restore_power:
	if (!(misc & ADC_PWR)) {
		now = readl(base + ADC_MISC);
		writel(now & ~ADC_PWR, base + ADC_MISC);
	}
	if ((readl(base + ADC_MISC) ^ misc) & ADC_PWR)
		return -EIO;
	return ret;
}

/* Только AP AUXADC. Соседние CCIF и отдельный AUXADC_MD не переключаем. */
static int adc_clocked(struct regmap *map, void __iomem *base, u32 trim)
{
	u32 old, val;
	int ret;

	ret = regmap_read(map, INFRA_STA, &old);
	if (ret)
		return ret;
	if (!(old & INFRA_ADC))
		return adc_sample(base, trim);
	ret = regmap_write(map, INFRA_CLR, INFRA_ADC);
	if (!ret)
		ret = regmap_read_poll_timeout(map, INFRA_STA, val,
					       !(val & INFRA_ADC), 5, 1000);
	if (!ret)
		ret = adc_sample(base, trim);
	if (regmap_write(map, INFRA_SET, INFRA_ADC) ||
	    regmap_read_poll_timeout(map, INFRA_STA, val, val & INFRA_ADC,
				     5, 1000))
		return -EIO;
	return ret;
}

static bool adc_prop(struct device_node *np, const char *name, u32 expected)
{
	u32 value;

	return !of_property_read_u32(np, name, &value) && value == expected;
}

static int adc_get_trim(struct device_node *np, u32 *trim)
{
	struct device_node *chosen;
	const u8 *tag;
	int len, ret = -EINVAL;

	if (!adc_prop(np, "mediatek,cali-en-bit", 20) ||
	    !adc_prop(np, "mediatek,cali-ge-bit", 10) ||
	    !adc_prop(np, "mediatek,cali-oe-bit", 0) ||
	    !adc_prop(np, "mediatek,cali-efuse-index", ADC_TRIM))
		return -EINVAL;
	chosen = of_find_node_by_path("/chosen");
	if (!chosen)
		return -ENODEV;
	/* В atag,devinfo длина и элементы LE, в отличие от свойств DT. */
	tag = of_get_property(chosen, "atag,devinfo", &len);
	if (tag && len >= 4 * (ADC_TRIM + 2) && !(len % 4) &&
	    get_unaligned_le32(tag) == len / 4 - 1) {
		*trim = get_unaligned_le32(tag + 4 * (ADC_TRIM + 1));
		if (*trim != U32_MAX)
			ret = 0;
	}
	of_node_put(chosen);
	return ret;
}

static int adc_direct(struct device_node *np)
{
	struct of_phandle_args gate, parent = {};
	struct resource res, infra;
	struct regmap *map;
	void __iomem *base;
	struct clk *clk;
	u32 trim;
	int ret;

	ret = adc_get_trim(np, &trim);
	if (ret)
		return ret;
	if (of_address_to_resource(np, 0, &res) ||
	    res.start != 0x11001000 || resource_size(&res) != SZ_4K ||
	    of_property_match_string(np, "clock-names", "main") != 0)
		return -EINVAL;
	ret = of_parse_phandle_with_args(np, "clocks", "#clock-cells", 0, &gate);
	if (ret)
		return ret;
	ret = -ENODEV;
	if (gate.args_count != 1 || gate.args[0] != 36 ||
	    !of_device_is_compatible(gate.np, "mediatek,infracfg_ao") ||
	    of_device_is_available(gate.np) ||
	    of_address_to_resource(gate.np, 0, &infra) ||
	    infra.start != 0x10001000 || resource_size(&infra) != SZ_4K)
		goto put_gate;
	map = syscon_node_to_regmap(gate.np);
	if (IS_ERR(map)) {
		ret = PTR_ERR(map);
		goto put_gate;
	}
	parent.np = of_find_node_by_path("/clocks/clk26m");
	if (!parent.np)
		goto put_gate;
	clk = of_clk_get_from_provider(&parent);
	of_node_put(parent.np);
	if (IS_ERR(clk)) {
		ret = PTR_ERR(clk);
		goto put_gate;
	}
	if (clk_get_rate(clk) != 26000000)
		goto put_clock;
	ret = -EBUSY;
	if (!request_mem_region(res.start, resource_size(&res), "fleur-auxadc"))
		goto put_clock;
	base = ioremap(res.start, resource_size(&res));
	ret = -ENOMEM;
	if (base) {
		ret = clk_prepare_enable(clk);
		if (!ret) {
			ret = adc_clocked(map, base, trim);
			clk_disable_unprepare(clk);
		}
		iounmap(base);
	}
	release_mem_region(res.start, resource_size(&res));
put_clock:
	clk_put(clk);
put_gate:
	of_node_put(gate.np);
	return ret;
}

static int adc_iio(struct device_node *md)
{
	struct platform_device *pdev = of_find_device_by_node(md);
	struct iio_channel *chan;
	int ret, mv;

	if (!pdev)
		return -EPROBE_DEFER;
	chan = iio_channel_get(&pdev->dev, "md-channel");
	put_device(&pdev->dev);
	if (IS_ERR(chan))
		return PTR_ERR(chan);
	ret = -EINVAL;
	if (chan->channel->channel == MD_CHANNEL) {
		ret = iio_read_channel_processed(chan, &mv);
		if (!ret)
			ret = mv >= 0 && mv <= 1500 ? mv : -ERANGE;
	}
	iio_channel_release(chan);
	return ret;
}

int __init fleur_ccci_auxadc_init(void)
{
	struct device_node *md;
	struct of_phandle_args ch;
	int ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	md = of_find_compatible_node(NULL, NULL, "mediatek,md_auxadc");
	if (!md)
		return -ENODEV;
	ret = of_parse_phandle_with_args(md, "io-channels", "#io-channel-cells", 0, &ch);
	if (ret)
		goto put_md;
	ret = -EINVAL;
	if (of_property_match_string(md, "io-channel-names", "md-channel") != 0 ||
	    ch.args_count != 1 || ch.args[0] != MD_CHANNEL ||
	    !of_device_is_compatible(ch.np, "mediatek,mt6768-auxadc"))
		goto put_adc;
	/* При активном IIO не захватываем его регистры даже после ошибки. */
	if (of_device_is_available(md) && of_device_is_available(ch.np))
		ret = adc_iio(md);
	else if (!of_device_is_available(md) && !of_device_is_available(ch.np))
		ret = adc_direct(ch.np);
	if (ret >= 0) {
		adc_mv = ret;
		pr_info("fleur-auxadc: channel=%d mv=%d\n", MD_CHANNEL, adc_mv);
		ret = 0;
	}
put_adc:
	of_node_put(ch.np);
put_md:
	of_node_put(md);
	return ret;
}

MODULE_DESCRIPTION("Fleur CCCI MT6781 AUXADC");
MODULE_IMPORT_NS("IIO_CONSUMER");
MODULE_LICENSE("GPL");
