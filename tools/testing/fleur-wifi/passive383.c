// SPDX-License-Identifier: GPL-2.0-only
/* Однократное наблюдение. В sysfs отдаётся копия без повторного опроса. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/reset.h>
#include "preflight383.h"

static char sample[128] = "passive=unavailable";

static int show383(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops383 = { .get = show383 };
module_param_cb(state, &ops383, NULL, 0400);

#ifdef VIRT383
#include "mock383.h"
#else
#include "board.h"
#include "slot-b.h"
extern int miel_scpsys_snapshot(struct pf_report_v2 *out);

static int capture383(struct pf_report_v2 *out, int *before, int *after)
{
	struct device_node *np, *wdt;
	struct of_phandle_args ref;
	struct reset_control *rst;
	const char *args;
	int len, rc = -ENODEV;

	if (!is_miel() || !of_chosen || !disabled("/consys@18002000") ||
	    !disabled("/wifi@18000000") || of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	args = of_get_property(of_chosen, "bootargs", &len);
	if (!slot_b(args, len))
		return -EPERM;
	np = of_find_node_by_path("/miel-wifi-resources");
	wdt = of_find_node_by_path("/toprgu@10007000");
	if (!np || !wdt || !of_device_is_available(np) || !of_device_is_available(wdt) ||
	    !of_device_is_compatible(np, "xiaomi,miel-v21-wifi-resources") ||
	    !of_device_is_compatible(wdt, "mediatek,mt6785-wdt") ||
	    !of_property_read_bool(wdt, "xiaomi,miel-v21-conn-reset") ||
	    of_property_match_string(np, "reset-names", "mcu") != 0 ||
	    of_property_count_u32_elems(np, "resets") != 2 ||
	    of_parse_phandle_with_args(np, "resets", "#reset-cells", 0, &ref))
		goto done;
	rc = ref.np == wdt && ref.args_count == 1 && ref.args[0] == 12 ? 0 : -EINVAL;
	of_node_put(ref.np);
	if (rc)
		goto done;
	/* Получаем только право опроса. Не вызываем assert/deassert/reset. */
	rst = of_reset_control_get_exclusive(np, "mcu");
	if (IS_ERR_OR_NULL(rst)) {
		rc = rst ? PTR_ERR(rst) : -ENODEV;
		goto done;
	}
	*before = reset_control_status(rst);
	rc = *before < 0 ? *before : miel_scpsys_snapshot(out);
	*after = reset_control_status(rst);
	reset_control_put(rst);
done:
	of_node_put(wdt);
	of_node_put(np);
	return rc;
}
#endif

static int __init passive383_init(void)
{
	struct pf_report_v2 pf = {};
	struct pf_report *r = &pf.base;
	int a = -1, b = -1, rc;

	rc = capture383(&pf, &a, &b);
	if (rc == -EAGAIN || rc == -ESTALE || (!rc && a >= 0 && b >= 0 && a != b))
		strscpy(sample, "passive=changed", sizeof(sample));
	else if (!rc && r->epoch && a == b && (a == 0 || a == 1))
		scnprintf(sample, sizeof(sample),
			  "passive=ok raw=%08x:%08x:%08x:%08x:%08x:%08x:%08x:%08x "
			  "mcu_reset=%d vcn18=%u%u%u",
			  pf.raw_prot, pf.raw_ack, pf.raw_prot1, pf.raw_ack1, pf.raw_cg,
			  pf.raw_sta, pf.raw_sta2, pf.raw_ctl, a,
			  r->request, r->en, r->stb);
	return 0;
}

static void __exit passive383_exit(void) {}
module_init(passive383_init);
module_exit(passive383_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur passive CONNSYS raw snapshot");
