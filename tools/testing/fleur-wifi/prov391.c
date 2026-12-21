// SPDX-License-Identifier: GPL-2.0-only
/* Проверка привязки поставщика VCN18 без включения регулятора. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>

enum prov_status {
	PROV_UNAVAILABLE, PROV_BLOCKED, PROV_OK, PROV_FAIL,
};

struct prov_result {
	enum prov_status status;
	const char *reason;
	u32 vcn_bound, wifi_bound, reg_ok;
	int volt, en;
	int spm_ret;
	u32 dev_vcn, dev_wifi, gate;
	int rst_ret;
	u32 v18_req, v18_en, v18_stb;
};

struct prov_hw {
	void *ctx;
	int (*prepare)(void *ctx, struct prov_result *r);
	void (*finish)(void *ctx);
	int (*snapshot)(void *ctx, u32 *req, u32 *en, u32 *stb);
	int (*scpsys_snapshot)(void *ctx);
	void (*bindings)(void *ctx, struct prov_result *r);
};

static void prov_block(struct prov_result *r, const char *reason)
{
	r->status = PROV_BLOCKED;
	r->reason = reason;
}

static void run_prov391(struct prov_hw *h, struct prov_result *r)
{
	u32 req = 0, en = 0, stb = 0;
	int snap_ret;
	bool ok;

	memset(r, 0, sizeof(*r));
	r->status = PROV_UNAVAILABLE;
	if (!h || !h->prepare || !h->bindings)
		return;
	if (h->prepare(h->ctx, r))
		return;

	snap_ret = h->snapshot ? h->snapshot(h->ctx, &req, &en, &stb) : -EIO;
	r->v18_req = req & 1;
	r->v18_en = en & 1;
	r->v18_stb = stb & 1;
	if (snap_ret) {
		prov_block(r, "pmic");
		goto out;
	}
	if (r->v18_req || r->v18_en || r->v18_stb) {
		prov_block(r, "v18");
		goto out;
	}
	r->spm_ret = h->scpsys_snapshot ? h->scpsys_snapshot(h->ctx) : -EIO;
	if (r->spm_ret) {
		prov_block(r, "spm");
		goto out;
	}
	h->bindings(h->ctx, r);
	ok = r->vcn_bound && r->wifi_bound && r->reg_ok &&
	     r->volt == 1800000 && r->en == 0;
	r->status = ok ? PROV_OK : PROV_FAIL;
out:
	if (h->finish)
		h->finish(h->ctx);
}

#ifdef VIRT391
#include "mock391.h"
#else
#include <linux/delay.h>
#include <linux/reset.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
#include "board.h"
#include "slot-b.h"
#include "layout.h"
#include "inc/scpsys/port.h"
#include "miel-wmt-memory.h"
#include "miel-pwrap.h"

static int board_prepare(void *ctx, struct prov_result *r)
{
	struct device_node *vcn = NULL, *wifi = NULL;
	const char *args, *mode;
	int len = 0, size = 0;

	(void)ctx;
	if (of_machine_is_compatible("linux,dummy-virt")) {
		prov_block(r, "board");
		return -ENODEV;
	}
	if (!is_miel() || !of_chosen || !disabled("/consys@18002000") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000") ||
	    !disabled("/scpsys@10001000") || !disabled("/sleep@10006000") ||
	    !disabled("/spmtwam@10006000") || !disabled("/dvfsrc@10012000") ||
	    !disabled("/mtk_lpm") || !miel_spm_safe()) {
		prov_block(r, "board");
		return -EACCES;
	}
	args = of_get_property(of_chosen, "bootargs", &len);
	mode = of_get_property(of_chosen, "xiaomi,miel-v17-spm-diag", &size);
	if (!slot_b(args, len) || !mode || size != sizeof("manual") ||
	    memcmp(mode, "manual", size)) {
		prov_block(r, "slot");
		return -EPERM;
	}
	mode = of_get_property(of_chosen, "xiaomi,miel-v21-wifi", &size);
	if (!mode || size != sizeof("manual") || memcmp(mode, "manual", size)) {
		prov_block(r, "mode");
		return -EPERM;
	}
	vcn = of_find_node_by_path("/miel-vcn-supplies");
	wifi = of_find_node_by_path("/miel-wifi-resources");
	if (!vcn || !wifi || !of_device_is_available(vcn) || !of_device_is_available(wifi) ||
	    !of_device_is_compatible(vcn, "xiaomi,miel-v21-vcn") ||
	    !of_device_is_compatible(wifi, "xiaomi,miel-v21-wifi-resources"))
		goto fail;
	of_node_put(vcn);
	of_node_put(wifi);
	return 0;
fail:
	of_node_put(vcn);
	of_node_put(wifi);
	prov_block(r, "node");
	return -ENODEV;
}

static void board_finish(void *ctx)
{
}

static int board_snapshot(void *ctx, u32 *req, u32 *en, u32 *stb)
{
	struct miel_supply s;
	int ret;

	(void)ctx;
	ret = miel_pwrap_snapshot(&s);
	if (ret)
		return ret;
	*req = s.request.vcn18 & 1;
	*en = (s.status18 >> 1) & 1;
	*stb = s.status18 & 1;
	return 0;
}

static int board_scpsys(void *ctx)
{
	struct pf_report_v2 pf;

	(void)ctx;
	return miel_scpsys_snapshot(&pf);
}

static bool exact_node(struct device_node *np, const char *path)
{
	struct device_node *target = of_find_node_by_path(path);
	bool ok = target && target == np;

	of_node_put(target);
	return ok;
}

static bool linked_node(struct device_node *np, const char *prop, const char *path)
{
	struct device_node *target = of_find_node_by_path(path);
	struct device_node *ref = of_parse_phandle(np, prop, 0);
	bool ok = target && target == ref &&
		  of_property_count_u32_elems(np, prop) == 1;

	of_node_put(target);
	of_node_put(ref);
	return ok;
}

static bool reset_link_node(struct device_node *np)
{
	struct of_phandle_args r;
	bool ok;

	if (of_property_count_u32_elems(np, "resets") != 2 ||
	    of_property_match_string(np, "reset-names", "mcu") != 0 ||
	    of_parse_phandle_with_args(np, "resets", "#reset-cells", 0, &r))
		return false;
	ok = r.args_count == 1 && r.args[0] == 12 &&
	     of_device_is_available(r.np) &&
	     of_device_is_compatible(r.np, "mediatek,mt6785-wdt") &&
	     of_property_read_bool(r.np, "xiaomi,miel-v21-conn-reset") &&
	     exact_node(r.np, "/toprgu@10007000");
	of_node_put(r.np);
	return ok;
}

static u32 gate_mask(void)
{
	struct device_node *np = of_find_node_by_path("/miel-wifi-resources");
	struct miel_wmt_regions pools;
	const char *mode;
	int size = 0;
	u32 m = 0;

	if (is_miel())
		m |= BIT(0);
	if (disabled("/infracfg_ao@10001000") && disabled("/consys@18002000"))
		m |= BIT(1);
	if (np && of_device_is_available(np) &&
	    of_device_is_compatible(np, "xiaomi,miel-v21-wifi-resources"))
		m |= BIT(2);
	if (np && linked_node(np, "xiaomi,consys", "/consys@18002000"))
		m |= BIT(3);
	if (np && linked_node(np, "xiaomi,scpsys", "/scpsys@10001000"))
		m |= BIT(4);
	if (np && linked_node(np, "xiaomi,infracfg", "/infracfg_ao@10001000"))
		m |= BIT(5);
	if (np && linked_node(np, "xiaomi,infra-owner", "/soc/clock-controller@10000000"))
		m |= BIT(6);
	mode = of_chosen ? of_get_property(of_chosen, "xiaomi,miel-v21-wifi", &size) : NULL;
	if (mode && size == sizeof("manual") && !memcmp(mode, "manual", size))
		m |= BIT(7);
	if (!miel_wmt_memory_get(&pools))
		m |= BIT(8);
	if (np && reset_link_node(np))
		m |= BIT(9);
	{
		static const char *const vcn[] = { "vcn18", "vcn28", "vcn33" };
		struct device_node *prov = of_find_node_by_path("/miel-vcn-supplies");
		unsigned int i;

		if (np && prov) {
			for (i = 0; i < ARRAY_SIZE(vcn); i++) {
				char prop[24];
				struct device_node *child, *ref;

				child = of_get_child_by_name(prov, vcn[i]);
				snprintf(prop, sizeof(prop), "%s-supply", vcn[i]);
				ref = of_parse_phandle(np, prop, 0);
				if (child && child == ref &&
				    of_device_is_available(child) &&
				    of_property_count_u32_elems(np, prop) == 1)
					m |= BIT(10 + i);
				of_node_put(child);
				of_node_put(ref);
			}
		}
		of_node_put(prov);
	}
	of_node_put(np);
	return m;
}

static struct platform_device *node_pdev(const char *path)
{
	struct device_node *np = of_find_node_by_path(path);
	struct platform_device *pdev;

	if (!np)
		return NULL;
	pdev = of_find_device_by_node(np);
	of_node_put(np);
	return pdev;
}

static u32 bound_name(struct platform_device *pdev, const char *name)
{
	u32 ok = 0;

	if (!pdev)
		return 0;
	device_lock(&pdev->dev);
	if (pdev->dev.driver && pdev->dev.driver->name &&
	    !strcmp(pdev->dev.driver->name, name))
		ok = 1;
	device_unlock(&pdev->dev);
	return ok;
}

static void board_bindings(void *ctx, struct prov_result *r)
{
	struct platform_device *vcn, *wifi;

	(void)ctx;
	vcn = node_pdev("/miel-vcn-supplies");
	r->dev_vcn = !!vcn;
	r->vcn_bound = bound_name(vcn, "miel-vcn");
	if (vcn)
		put_device(&vcn->dev);
	wifi = node_pdev("/miel-wifi-resources");
	r->dev_wifi = !!wifi;
	r->wifi_bound = bound_name(wifi, "miel-wifi-resources");
	r->gate = gate_mask();
	if (wifi) {
		struct reset_control *rst;
		struct regulator *reg;

		rst = reset_control_get_exclusive_released(&wifi->dev, "mcu");
		if (IS_ERR_OR_NULL(rst)) {
			r->rst_ret = IS_ERR(rst) ? PTR_ERR(rst) : -ENODEV;
		} else {
			int a = reset_control_acquire(rst);

			if (a) {
				r->rst_ret = a;
			} else {
				int s = reset_control_status(rst);

				reset_control_release(rst);
				r->rst_ret = s < 0 ? s : 0;
			}
			reset_control_put(rst);
		}
		reg = regulator_get_optional(&wifi->dev, "vcn18");
		if (IS_ERR_OR_NULL(reg)) {
			r->reg_ok = 0;
			r->volt = 0;
			r->en = 0;
		} else {
			r->reg_ok = 1;
			r->volt = regulator_get_voltage(reg);
			r->en = regulator_is_enabled(reg);
			regulator_put(reg);
		}
		put_device(&wifi->dev);
	} else {
		r->rst_ret = -ENODEV;
		r->reg_ok = 0;
		r->volt = 0;
		r->en = 0;
	}
}

static void capture391(struct prov_result *r)
{
	struct prov_hw hw = {
		.ctx = NULL, .prepare = board_prepare, .finish = board_finish,
		.snapshot = board_snapshot, .scpsys_snapshot = board_scpsys,
		.bindings = board_bindings,
	};

	run_prov391(&hw, r);
}
#endif

static char sample[128] = "prov=unavailable";

static const char *status_name(enum prov_status s)
{
	switch (s) {
	case PROV_OK:
		return "ok";
	case PROV_FAIL:
		return "fail";
	case PROV_BLOCKED:
		return "blocked";
	default:
		return "unavailable";
	}
}

static void format391(char *buf, size_t len, const struct prov_result *r)
{
	if (r->status == PROV_UNAVAILABLE) {
		scnprintf(buf, len, "prov=unavailable");
		return;
	}
	if (r->status == PROV_BLOCKED) {
		scnprintf(buf, len, "prov=blocked:%s",
			  r->reason ? r->reason : "prepare");
		return;
	}
	scnprintf(buf, len,
		  "prov=%s spm=%d dev=%u%u gate=%04x rst=%d vcn=%u wifi=%u "
		  "reg=%u volt=%d en=%d v18=%u%u%u",
		  status_name(r->status), r->spm_ret, r->dev_vcn, r->dev_wifi,
		  r->gate, r->rst_ret, r->vcn_bound, r->wifi_bound,
		  r->reg_ok, r->volt, r->en,
		  r->v18_req, r->v18_en, r->v18_stb);
}

static int show391(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops391 = { .get = show391 };
module_param_cb(state, &ops391, NULL, 0400);

static int __init prov391_init(void)
{
	struct prov_result result;

	capture391(&result);
	format391(sample, sizeof(sample), &result);
	return 0;
}

static void __exit prov391_exit(void) {}
module_init(prov391_init);
module_exit(prov391_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur VCN18 provider binding preflight");
