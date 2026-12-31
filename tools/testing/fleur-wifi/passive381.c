// SPDX-License-Identifier: GPL-2.0-only
/* Однократное наблюдение. В sysfs отдаётся копия без повторного опроса. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/reset.h>
#include "preflight.h"

static char sample[112] = "passive=unavailable";

static int show381(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops381 = { .get = show381 };
module_param_cb(state, &ops381, NULL, 0400);

#ifdef VIRT381
#include "mock381.h"
#else
#include "board.h"
#include "slot-b.h"
extern int miel_scpsys_snapshot(struct pf_report_v2 *out);

static int capture381(struct pf_report_v2 *out, int *before, int *after)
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

static int __init passive381_init(void)
{
	struct pf_report_v2 pf = {};
	struct pf_report *r = &pf.base;
	int a = -1, b = -1, rc;

	rc = capture381(&pf, &a, &b);
	if (rc == -EAGAIN || rc == -ESTALE || (!rc && a >= 0 && b >= 0 && a != b))
		strscpy(sample, "passive=changed", sizeof(sample));
	else if (!rc && r->epoch && a == b && (a == 0 || a == 1))
		scnprintf(sample, sizeof(sample),
			  "passive=ok spm=%u%u:%02x bus=%05x:%05x ccif_gated=%u mcu_reset=%d vcn18=%u%u%u",
			  r->sta, r->sta2, r->ctl, r->protect, r->ack, r->ccif_gated,
			  a, r->request, r->en, r->stb);
	return 0;
}

static void __exit passive381_exit(void) {}
module_init(passive381_init);
module_exit(passive381_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur passive CONNSYS snapshot");
