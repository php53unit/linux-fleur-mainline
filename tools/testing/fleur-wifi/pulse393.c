// SPDX-License-Identifier: GPL-2.0-only
/* Управляемый импульс VCN18 по предусловиям v390 и прямому PWRAP. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>
#include <linux/reset.h>
#include <linux/delay.h>
#include "inc/scpsys/port.h"

enum pulse_status {
	PULSE_UNAVAILABLE, PULSE_BLOCKED, PULSE_OK, PULSE_FAIL,
};

struct pulse_sample {
	u8 req, en, stb;
};

struct pulse_result {
	enum pulse_status status;
	const char *reason;
	u32 wmt_conn, wmt_wifi;
	int rst, on_ret, off_ret;
	u8 pre, on, off, final_v18;
	bool have_pre, have_on, have_off, have_final_v18;
	struct pf_report_v2 pf;
};

struct pulse_hw {
	void *ctx;
	int (*prepare)(void *ctx, struct pulse_result *r);
	void (*finish)(void *ctx);
	int (*snapshot)(void *ctx, struct pulse_sample *s);
	int (*preflight)(void *ctx, struct pf_report_v2 *pf);
	int (*bindings)(void *ctx);
	int (*reset_status)(void *ctx);
	int (*wmt_sizes)(void *ctx, u32 *conn, u32 *wifi);
	int (*vcn_switch)(void *ctx, bool on);
	void (*settle)(void *ctx);
};

static void pulse_block(struct pulse_result *r, const char *reason)
{
	r->status = PULSE_BLOCKED;
	r->reason = reason;
}

static u8 sample_bits(const struct pulse_sample *s)
{
	return (s->req ? 4 : 0) | (s->en ? 2 : 0) | (s->stb ? 1 : 0);
}

static bool profile_ok(const struct pf_report_v2 *pf)
{
	return (pf->base.op_en & 0xf) == 1 && !(pf->base.op_cfg & 0xe) &&
	       pf->base.vosel == 12 && pf->base.vocal == 0;
}

static bool state_ok(const struct pf_report_v2 *pf)
{
	return pf->base.vcn18 == PF_OFF && pf->base.domain == PF_OFF &&
	       !pf->base.sta && !pf->base.sta2 && pf->base.ctl == 0x12 &&
	       !pf->base.protect && pf->base.ack == 0x50000 &&
	       !pf->base.ccif_gated;
}

static void final_v18(struct pulse_result *r, const struct pulse_hw *h)
{
	struct pulse_sample s;

	if (!h->snapshot || h->snapshot(h->ctx, &s))
		return;
	r->final_v18 = sample_bits(&s);
	r->have_final_v18 = true;
}

static void fail_pulse(struct pulse_result *r, const char *reason,
		       const struct pulse_hw *h)
{
	r->status = PULSE_FAIL;
	r->reason = reason;
	final_v18(r, h);
}

static void run_pulse393(struct pulse_hw *h, struct pulse_result *r)
{
	struct pf_report_v2 pf;
	struct pulse_sample s;
	u32 conn = 0, wifi = 0, conn2 = 0, wifi2 = 0;

	memset(r, 0, sizeof(*r));
	r->status = PULSE_UNAVAILABLE;
	if (!h || !h->prepare || !h->snapshot || !h->preflight ||
	    !h->vcn_switch)
		return;
	if (h->prepare(h->ctx, r))
		goto out;

	if (h->snapshot(h->ctx, &s)) {
		pulse_block(r, "pmic");
		goto out;
	}
	r->pre = sample_bits(&s);
	r->have_pre = true;
	if (r->pre) {
		pulse_block(r, "v18");
		goto out;
	}
	if (h->bindings && h->bindings(h->ctx)) {
		pulse_block(r, "prov");
		goto out;
	}
	if (h->preflight(h->ctx, &pf)) {
		pulse_block(r, "preflight");
		goto out;
	}
	if (!profile_ok(&pf)) {
		pulse_block(r, "profile");
		goto out;
	}
	if (pf.base.vcn18 != PF_OFF) {
		pulse_block(r, "preflight-v18");
		goto out;
	}
	if (pf.base.domain != PF_OFF || pf.base.sta || pf.base.sta2 ||
	    pf.base.ctl != 0x12) {
		pulse_block(r, "domain");
		goto out;
	}
	if (pf.base.protect) {
		pulse_block(r, "prot");
		goto out;
	}
	if (pf.base.ack != 0x50000) {
		pulse_block(r, "ack");
		goto out;
	}
	if (pf.base.ccif_gated) {
		pulse_block(r, "ccif");
		goto out;
	}
	if (h->reset_status && h->reset_status(h->ctx) != 1) {
		pulse_block(r, "reset");
		goto out;
	}
	if (h->wmt_sizes && (h->wmt_sizes(h->ctx, &conn, &wifi) ||
			     conn != 0x500000 || wifi != 0x600000)) {
		pulse_block(r, "wmt");
		goto out;
	}
	r->rst = 1;
	r->wmt_conn = conn;
	r->wmt_wifi = wifi;
	r->pf = pf;

	r->on_ret = h->vcn_switch(h->ctx, true);
	if (r->on_ret) {
		fail_pulse(r, "on", h);
		goto out;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->snapshot(h->ctx, &s) || sample_bits(&s) != 7) {
		fail_pulse(r, "on-verify", h);
		goto out;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->snapshot(h->ctx, &s) || sample_bits(&s) != 7) {
		fail_pulse(r, "on-hold", h);
		goto out;
	}
	r->on = 7;
	r->have_on = true;

	r->off_ret = h->vcn_switch(h->ctx, false);
	if (r->off_ret) {
		fail_pulse(r, "off", h);
		goto out;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->snapshot(h->ctx, &s) || sample_bits(&s) != 0) {
		fail_pulse(r, "off-verify", h);
		goto out;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->snapshot(h->ctx, &s) || sample_bits(&s) != 0) {
		fail_pulse(r, "off-hold", h);
		goto out;
	}
	r->off = 0;
	r->have_off = true;

	if (h->bindings && h->bindings(h->ctx)) {
		fail_pulse(r, "restore", h);
		goto out;
	}
	if (h->preflight(h->ctx, &pf) || !profile_ok(&pf) || !state_ok(&pf) ||
	    (h->reset_status && h->reset_status(h->ctx) != 1) ||
	    (h->wmt_sizes && (h->wmt_sizes(h->ctx, &conn2, &wifi2) ||
			      conn2 != conn || wifi2 != wifi))) {
		fail_pulse(r, "restore", h);
		goto out;
	}
	r->pf = pf;
	r->status = PULSE_OK;
out:
	if (h->finish)
		h->finish(h->ctx);
}

#ifdef VIRT393
#include "mock393.h"
#else
#include "board.h"
#include "slot-b.h"
#include "miel-pwrap.h"
#include "miel-wmt-memory.h"
#include "pulse393-api.h"
#include "layout.h"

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

static int bound_name(struct platform_device *pdev, const char *name)
{
	int ret = 0;

	if (!pdev)
		return 0;
	device_lock(&pdev->dev);
	if (pdev->dev.driver && pdev->dev.driver->name &&
	    !strcmp(pdev->dev.driver->name, name))
		ret = 1;
	device_unlock(&pdev->dev);
	return ret;
}

static int board_prepare(void *ctx, struct pulse_result *r)
{
	const char *args, *mode;
	int len = 0, size = 0;

	(void)ctx;
	if (of_machine_is_compatible("linux,dummy-virt")) {
		pulse_block(r, "board");
		return -ENODEV;
	}
	if (!is_miel() || !of_chosen || !disabled("/consys@18002000") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000") ||
	    !disabled("/scpsys@10001000") || !disabled("/sleep@10006000") ||
	    !disabled("/spmtwam@10006000") || !disabled("/dvfsrc@10012000") ||
	    !disabled("/mtk_lpm") || !miel_spm_safe()) {
		pulse_block(r, "board");
		return -EACCES;
	}
	args = of_get_property(of_chosen, "bootargs", &len);
	mode = of_get_property(of_chosen, "xiaomi,miel-v17-spm-diag", &size);
	if (!slot_b(args, len) || !mode || size != sizeof("manual") ||
	    memcmp(mode, "manual", size)) {
		pulse_block(r, "slot");
		return -EPERM;
	}
	mode = of_get_property(of_chosen, "xiaomi,miel-v21-wifi", &size);
	if (!mode || size != sizeof("manual") || memcmp(mode, "manual", size)) {
		pulse_block(r, "mode");
		return -EPERM;
	}
	return 0;
}

static void board_finish(void *ctx)
{
	(void)ctx;
}

static int board_snapshot(void *ctx, struct pulse_sample *s)
{
	struct miel_supply supply;
	int ret;

	(void)ctx;
	ret = miel_pwrap_snapshot(&supply);
	if (ret)
		return ret;
	s->req = supply.request.vcn18 & 1;
	s->en = (supply.status18 >> 1) & 1;
	s->stb = supply.status18 & 1;
	return 0;
}

static int board_preflight(void *ctx, struct pf_report_v2 *pf)
{
	(void)ctx;
	return miel_scpsys_snapshot(pf);
}

static int board_bindings(void *ctx)
{
	struct platform_device *vcn, *wifi;
	struct regulator *reg;
	int ret = 0;

	(void)ctx;
	vcn = node_pdev("/miel-vcn-supplies");
	if (!bound_name(vcn, "miel-vcn"))
		ret = -ENODEV;
	if (vcn)
		put_device(&vcn->dev);
	wifi = node_pdev("/miel-wifi-resources");
	if (!bound_name(wifi, "miel-wifi-resources"))
		ret = -ENODEV;
	if (!ret && wifi) {
		reg = regulator_get_optional(&wifi->dev, "vcn18");
		if (IS_ERR_OR_NULL(reg)) {
			ret = -ENODEV;
		} else {
			if (regulator_get_voltage(reg) != 1800000 ||
			    regulator_is_enabled(reg) != 0)
				ret = -EBUSY;
			regulator_put(reg);
		}
	}
	if (wifi)
		put_device(&wifi->dev);
	return ret;
}

static int board_reset_status(void *ctx)
{
	struct platform_device *wifi = node_pdev("/miel-wifi-resources");
	struct reset_control *rst;
	int ret = -ENODEV, s;

	(void)ctx;
	if (!wifi)
		return -ENODEV;
	rst = reset_control_get_exclusive_released(&wifi->dev, "mcu");
	if (IS_ERR_OR_NULL(rst)) {
		ret = IS_ERR(rst) ? PTR_ERR(rst) : -ENODEV;
	} else {
		s = reset_control_acquire(rst);
		if (s) {
			ret = s;
		} else {
			ret = reset_control_status(rst);
			reset_control_release(rst);
		}
		reset_control_put(rst);
	}
	put_device(&wifi->dev);
	return ret;
}

static int board_wmt_sizes(void *ctx, u32 *conn, u32 *wifi)
{
	struct miel_wmt_regions r;
	int ret;

	(void)ctx;
	ret = miel_wmt_memory_get(&r);
	if (!ret) {
		*conn = (u32)r.conn_size;
		*wifi = (u32)r.wifi_size;
	}
	return ret;
}

static int board_switch(void *ctx, bool on)
{
	(void)ctx;
	return miel_pwrap_vcn393_switch(on);
}

static void board_settle(void *ctx)
{
	(void)ctx;
	usleep_range(1000, 1200);
}

static void capture393(struct pulse_result *r)
{
	struct pulse_hw hw = {
		.ctx = NULL, .prepare = board_prepare, .finish = board_finish,
		.snapshot = board_snapshot, .preflight = board_preflight,
		.bindings = board_bindings, .reset_status = board_reset_status,
		.wmt_sizes = board_wmt_sizes, .vcn_switch = board_switch,
		.settle = board_settle,
	};

	run_pulse393(&hw, r);
}
#endif

static char sample[256] = "pulse=unavailable";

static void format393(char *buf, size_t len, const struct pulse_result *r)
{
	const struct pulse_sample pre = {
		.req = (r->pre >> 2) & 1, .en = (r->pre >> 1) & 1,
		.stb = r->pre & 1,
	};
	u32 conn = r->wmt_conn, wifi = r->wmt_wifi;

	if (r->status == PULSE_UNAVAILABLE) {
		scnprintf(buf, len, "pulse=unavailable");
		return;
	}
	if (r->status == PULSE_BLOCKED) {
		scnprintf(buf, len, "pulse=blocked:%s",
			  r->reason ? r->reason : "prepare");
		return;
	}
	if (r->status == PULSE_FAIL) {
		char bits[4] = "---";

		if (r->have_final_v18) {
			bits[0] = '0' + ((r->final_v18 >> 2) & 1);
			bits[1] = '0' + ((r->final_v18 >> 1) & 1);
			bits[2] = '0' + (r->final_v18 & 1);
		}
		scnprintf(buf, len, "pulse=fail:%s v18=%s ret=%d:%d",
			  r->reason ? r->reason : "write", bits,
			  r->on_ret, r->off_ret);
		return;
	}
	scnprintf(buf, len,
		  "pulse=ok pre=%u%u%u on=%u%u%u off=%u%u%u "
		  "spm=%u%u:%02x bus=%05x:%05x ccif=%u rst=%d "
		  "v18=%u%u%u wmt=%u:%u prof=%s",
		  pre.req, pre.en, pre.stb,
		  r->on >> 2 & 1, r->on >> 1 & 1, r->on & 1,
		  r->off >> 2 & 1, r->off >> 1 & 1, r->off & 1,
		  r->pf.base.sta, r->pf.base.sta2, r->pf.base.ctl,
		  r->pf.base.protect, r->pf.base.ack, r->pf.base.ccif_gated,
		  r->rst, r->pf.base.request, r->pf.base.en, r->pf.base.stb,
		  conn >> 20, wifi >> 20, profile_ok(&r->pf) ? "ok" : "bad");
}

static int show393(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops393 = { .get = show393 };
module_param_cb(state, &ops393, NULL, 0400);

static int __init pulse393_init(void)
{
	struct pulse_result result;

	capture393(&result);
	format393(sample, sizeof(sample), &result);
	return 0;
}

static void __exit pulse393_exit(void) {}
module_init(pulse393_init);
module_exit(pulse393_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur VCN18 controlled pulse via PWRAP");
