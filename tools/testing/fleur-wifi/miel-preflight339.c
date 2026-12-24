// SPDX-License-Identifier: GPL-2.0-only
/* Диагностика до питания. Даже полный DT не даёт прав на MMIO или SMC. */
#include <linux/module.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include "../pwrap/miel-wmt.h"

#ifdef EMI340
static bool bound339(struct device_node *np);
#include "emi340.h"
#endif

static struct device_node *node339(const char *root, const char *suffix)
{
	char path[128];

	if (snprintf(path, sizeof(path), "%s%s", root, suffix) >= sizeof(path))
		return NULL;
	return of_find_node_by_path(path);
}

static bool link339(struct device_node *np, const char *name, int index,
		    struct device_node *target, const char *cells, int id)
{
	struct of_phandle_args ref;
	bool ok;

	if (!np || !target)
		return false;
	if (!cells) {
		struct device_node *n = of_parse_phandle(np, name, 0);

		ok = n == target && of_property_count_u32_elems(np, name) == 1;
		of_node_put(n);
		return ok;
	}
	if (of_parse_phandle_with_args(np, name, cells, index, &ref))
		return false;
	ok = ref.np == target && ref.args_count == 1 && ref.args[0] == id;
	of_node_put(ref.np);
	return ok;
}

static bool reg339(struct device_node *np, int index, u32 base, u32 size)
{
	u32 cells[4];
	int i;

	if (!np || index < 0)
		return false;
	for (i = 0; i < 4; i++)
		if (of_property_read_u32_index(np, "reg", 4 * index + i, &cells[i]))
			return false;
	return !cells[0] && cells[1] == base && !cells[2] && cells[3] == size;
}

static bool supply339(struct device_node *np, const char *name)
{
	struct device_node *n;
	char prop[32];
	bool ok;

	snprintf(prop, sizeof(prop), "%s-supply", name);
	n = of_parse_phandle(np, prop, 0);
	ok = n && of_device_is_available(n) && of_property_count_u32_elems(np, prop) == 1 &&
	     of_property_match_string(n, "regulator-name", name) == 0;
	of_node_put(n);
	return ok;
}

/* Проверяем привязку драйвера без вызовов probe и runtime PM.
 * Это снимок состояния, он не передаёт права на устройство. */
static bool bound339(struct device_node *np)
{
	struct platform_device *pdev;
	bool bound;

	if (!np)
		return false;
	pdev = of_find_device_by_node(np);
	if (!pdev)
		return false;
	device_lock(&pdev->dev);
	bound = device_is_bound(&pdev->dev);
	device_unlock(&pdev->dev);
	put_device(&pdev->dev);
	return bound;
}

static int inspect339(const char *root, const char *label)
{
	struct device_node *w = node339(root, "/wifi@18000000");
	struct device_node *c = node339(root, "/consys@18002000");
	struct device_node *r = node339(root, "/miel-wifi-resources");
	struct device_node *wdt = node339(root, "/toprgu@10007000");
	struct device_node *sp = node339(root, "/scpsys@10001000");
	struct device_node *inf = node339(root, "/infracfg_ao@10001000");
	struct device_node *owner = node339(root, "/soc/clock-controller@10000000");
	struct device_node *ss = node339(root, "/sspm@10400000");
	struct device_node *pw = node339(root, "/pwrap@1000d000");
	const char *first __maybe_unused = NULL;
	unsigned int errors = 0;
#ifdef EMI340
	int result340;
#endif
	u32 irq[3];
	int mem = c && w ? miel_emi_check(miel_find_pool(c, 0), miel_find_pool(w, 0)) : -ENODEV;

#define CHECK339(reason, condition) do { \
	if (!(condition)) { \
		if (!first) first = reason; \
		errors++; \
		pr_info("FLEUR339 %s invalid=%s\n", label, reason); \
	} \
} while (0)
	CHECK339("clients", w && c && of_device_is_compatible(w, "mediatek,wifi") &&
		 of_device_is_compatible(c, "mediatek,mt6781-consys") &&
		 of_property_match_string(w, "status", "disabled") == 0 &&
		 of_property_match_string(c, "status", "disabled") == 0);
	CHECK339("memory", !mem);
	CHECK339("axi", reg339(w, 0, 0x18000000, SZ_1M));
	CHECK339("mcu", reg339(c, 0, 0x18002000, SZ_4K));
	CHECK339("hif", reg339(c, 4, 0x18007000, SZ_4K));
	CHECK339("irq", w && of_property_count_u32_elems(w, "interrupts") == 3 &&
		 !of_property_read_u32_array(w, "interrupts", irq, 3) &&
		 !irq[0] && irq[1] == 285 && irq[2] == 4);
	CHECK339("resources", r && of_device_is_available(r) &&
		 of_device_is_compatible(r, "xiaomi,miel-v21-wifi-resources") &&
		 link339(r, "xiaomi,consys", 0, c, NULL, 0));
	CHECK339("scpsys", link339(r, "xiaomi,scpsys", 0, sp, NULL, 0) &&
		 link339(r, "xiaomi,infracfg", 0, inf, NULL, 0) &&
		 link339(r, "xiaomi,infra-owner", 0, owner, NULL, 0) &&
		 reg339(c, 2, 0x10001000, SZ_4K) && reg339(c, 3, 0x10006000, SZ_4K));
	CHECK339("clocks", c && of_property_match_string(c, "clock-names", "conn") == 0 &&
		 of_property_match_string(c, "clock-names", "ccif") == 1 &&
		 link339(c, "clocks", 0, sp, "#clock-cells", 2) &&
		 link339(c, "clocks", 1, inf, "#clock-cells", 102));
	CHECK339("reset12", link339(r, "resets", 0, wdt, "#reset-cells", 12) &&
		 of_property_match_string(r, "reset-names", "mcu") == 0 &&
		 of_device_is_available(wdt) && of_device_is_compatible(wdt, "mediatek,mt6785-wdt") &&
		 of_property_read_bool(wdt, "xiaomi,miel-v21-conn-reset"));
	CHECK339("pwrap", reg339(pw, 0, 0x1000d000, SZ_4K) &&
		 of_device_is_compatible(pw, "mediatek,mt6781-pwrap"));
	CHECK339("pmic-ipi", link339(r, "mboxes", 0, ss, "#mbox-cells", 2) &&
		 of_property_match_string(r, "mbox-names", "pmic") == 0 &&
		 of_device_is_available(ss) && of_device_is_compatible(ss, "mediatek,sspm") &&
		 reg339(ss, of_property_match_string(ss, "reg-names", "mbox2_base"),
			0x10470000, 0x100));
	CHECK339("supplies", r && supply339(r, "vcn18") && supply339(r, "vcn28") &&
		 supply339(r, "vcn33"));
#undef CHECK339
	pr_info("FLEUR339 %s bound reset=%d sspm=%d infra=%d resources=%d\n",
		label, bound339(wdt), bound339(ss), bound339(owner), bound339(r));
#ifdef EMI340
	result340 = errors ? -ENODEV : pools340(c, w);
#endif
	of_node_put(w);
	of_node_put(c);
	of_node_put(r);
	of_node_put(wdt);
	of_node_put(sp);
	of_node_put(inf);
	of_node_put(owner);
	of_node_put(ss);
	of_node_put(pw);
#ifdef EMI340
	return result340;
#else
	/* Сведения DT не подтверждают владение, состояние DMA и блокировку EMI. */
	pr_info("MIEL19 V339 %s mem=%d invalid=%u stop=%s power=untouched\n",
		label, mem, errors, first ?: "emi-owner-unverified");
	if (!errors)
		pr_info("FLEUR339 unverified=emi-owner,gps-dma,sspm-drain,adie,reset-status,mcu-event,wlan-dma\n");
	return errors ? -ENODEV : -EACCES;
#endif
}

static int __init preflight339_init(void)
{
#if defined(EMI340) && !defined(VIRT340)
	if (of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
#else
	if (of_machine_is_compatible("linux,dummy-virt")) {
		inspect339("", "virt");
		inspect339("/chosen/bad339", "bad");
		return inspect339("/chosen/v65", "v65");
	}
#endif
	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781")) {
		pr_info("FLEUR339 stop=unsupported-board\n");
		return -ENODEV;
	}
	return inspect339("", "board");
}
module_init(preflight339_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur read-only Wi-Fi preflight before power");
