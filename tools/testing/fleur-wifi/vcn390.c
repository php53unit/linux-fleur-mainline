// SPDX-License-Identifier: GPL-2.0-only
/* Пассивная проверка профиля VCN18 и готовности к включению без записи. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>

#define VCN390_PROT0 0x16000u
#define VCN390_PROT1 0x40000u
#define VCN390_OFF 0x12u
#define VCN390_ACK_BASE 0x50000u
#define VCN390_WMT_CONN_SIZE 0x500000u
#define VCN390_WMT_WIFI_SIZE 0x600000u

/* Разрешённые для чтения регистры VCN18 в окне PWRAP. */
#define VCN390_VCN18_CON0 0x1c58u
#define VCN390_VCN18_CON1 0x1c66u
#define VCN390_VCN18_OP_EN 0x1c5au
#define VCN390_VCN18_OP_CFG 0x1c60u
#define VCN390_VCN18_ANA 0x1e8cu
#define VCN390_XO_CON 0x0788u

enum vcn_status {
	VCN_UNAVAILABLE, VCN_BLOCKED, VCN_OK, VCN_PROFILE_FAIL, VCN_VIEW_FAIL,
};

struct vcn_result {
	enum vcn_status status;
	const char *reason;
	u32 key, sta, sta2, ctl;
	u32 prot0, ack0, prot1, ack1;
	u32 ccif_gated;
	int rst;
	u32 v18_req, v18_en, v18_stb;
	u32 wmt_conn, wmt_wifi;
	u32 raw[6];
	bool prof_ok;
};

struct vcn_hw {
	void *ctx;
	int (*prepare)(void *ctx, struct vcn_result *r);
	void (*finish)(void *ctx);
	u32 (*rd_spm)(void *ctx, u16 off);
	u32 (*rd_infra)(void *ctx, u16 off);
	int (*reset_status)(void *ctx);
	int (*snapshot)(void *ctx, u32 *req, u32 *en, u32 *stb);
	int (*wmt_sizes)(void *ctx, u32 *conn, u32 *wifi);
	int (*read_vcn)(void *ctx, u32 raw[6]);
};

static void vcn_block(struct vcn_result *r, const char *reason)
{
	r->status = VCN_BLOCKED;
	r->reason = reason;
}

static u32 masked_bus(u32 bank0, u32 bank1)
{
	return (bank0 & VCN390_PROT0) | (bank1 & VCN390_PROT1);
}

static void run_vcn390(struct vcn_hw *h, struct vcn_result *r)
{
	u32 req = 0, en = 0, stb = 0, conn = 0, wifi = 0;
	u32 cg;
	int rst, snap_ret, wmt_ret;

	memset(r, 0, sizeof(*r));
	r->status = VCN_UNAVAILABLE;
	if (!h || !h->prepare)
		return;
	if (h->prepare(h->ctx, r))
		return;

	r->key = h->rd_spm(h->ctx, 0x000);
	r->sta = h->rd_spm(h->ctx, 0x16c);
	r->sta2 = h->rd_spm(h->ctx, 0x170);
	r->ctl = h->rd_spm(h->ctx, 0x304);
	r->prot0 = h->rd_infra(h->ctx, 0x220);
	r->ack0 = h->rd_infra(h->ctx, 0x228);
	r->prot1 = h->rd_infra(h->ctx, 0x250);
	r->ack1 = h->rd_infra(h->ctx, 0x258);
	cg = h->rd_infra(h->ctx, 0x0c8);
	r->ccif_gated = !!(cg & BIT(24));
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	r->rst = rst > 0 ? 1 : 0;
	snap_ret = h->snapshot ? h->snapshot(h->ctx, &req, &en, &stb) : -EIO;
	r->v18_req = req & 1;
	r->v18_en = en & 1;
	r->v18_stb = stb & 1;
	wmt_ret = h->wmt_sizes ? h->wmt_sizes(h->ctx, &conn, &wifi) : -EIO;
	r->wmt_conn = conn;
	r->wmt_wifi = wifi;

	if (!(r->key & BIT(0))) {
		vcn_block(r, "key");
		goto out;
	}
	if (((r->sta >> 1) & 1) || ((r->sta2 >> 1) & 1)) {
		vcn_block(r, "power");
		goto out;
	}
	if ((r->ctl & 0x1f) != VCN390_OFF) {
		vcn_block(r, "ctl");
		goto out;
	}
	if (masked_bus(r->prot0, r->prot1)) {
		vcn_block(r, "prot");
		goto out;
	}
	if (masked_bus(r->ack0, r->ack1) != VCN390_ACK_BASE) {
		vcn_block(r, "bus");
		goto out;
	}
	if (r->ccif_gated) {
		vcn_block(r, "ccif");
		goto out;
	}
	if (rst != 1) {
		vcn_block(r, "reset");
		goto out;
	}
	if (snap_ret) {
		vcn_block(r, "pmic");
		goto out;
	}
	if (r->v18_req || r->v18_en || r->v18_stb) {
		vcn_block(r, "v18");
		goto out;
	}
	if (wmt_ret || r->wmt_conn != VCN390_WMT_CONN_SIZE ||
	    r->wmt_wifi != VCN390_WMT_WIFI_SIZE) {
		vcn_block(r, "wmt");
		goto out;
	}

	if (!h->read_vcn || h->read_vcn(h->ctx, r->raw)) {
		r->status = VCN_VIEW_FAIL;
		goto out;
	}
	r->prof_ok = (r->raw[2] & 0xf) == 1 && !(r->raw[3] & 0xe) &&
		     (r->raw[4] & 0xf0f) == 0xc00;
	r->status = r->prof_ok ? VCN_OK : VCN_PROFILE_FAIL;
out:
	if (h->finish)
		h->finish(h->ctx);
}

#ifdef VIRT390
#include "mock390.h"
#else
#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/sizes.h>
#include <linux/delay.h>
#include <linux/reset.h>
#include <linux/of_address.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
#include "board.h"
#include "slot-b.h"
#include "layout.h"
#include "view.h"
#include "miel-pwrap.h"
#include "miel-wmt-memory.h"

struct board_ctx {
	void __iomem *spm;
	void __iomem *infra;
	struct miel_view view;
	bool view_held;
	struct reset_control *rst;
};

static struct board_ctx board;

static u32 board_rd_spm(void *ctx, u16 off)
{
	struct board_ctx *b = ctx;

	return readl(b->spm + off);
}

static u32 board_rd_infra(void *ctx, u16 off)
{
	struct board_ctx *b = ctx;

	return readl(b->infra + off);
}

static int board_reset_status(void *ctx)
{
	struct board_ctx *b = ctx;

	return reset_control_status(b->rst);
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

static int board_wmt_sizes(void *ctx, u32 *conn, u32 *wifi)
{
	struct miel_wmt_regions r;
	int ret;

	(void)ctx;
	ret = miel_wmt_memory_get(&r);
	if (ret)
		return ret;
	*conn = (u32)r.conn_size;
	*wifi = (u32)r.wifi_size;
	return 0;
}

static int board_read_vcn(void *ctx, u32 raw[6])
{
	static const u16 regs[6] = {
		VCN390_VCN18_CON0, VCN390_VCN18_CON1, VCN390_VCN18_OP_EN,
		VCN390_VCN18_OP_CFG, VCN390_VCN18_ANA, VCN390_XO_CON,
	};
	struct miel_view v;
	int ret, i;

	(void)ctx;
	ret = miel_pwrap_view_begin(&v);
	if (ret)
		return ret;
	for (i = 0; i < 6; i++) {
		ret = v.read(&v, regs[i], &raw[i]);
		if (ret)
			break;
	}
	if (!ret)
		ret = v.valid(&v);
	v.end(&v);
	return ret;
}

static void board_finish(struct board_ctx *b)
{
	if (b->rst)
		reset_control_put(b->rst);
	if (b->view_held)
		b->view.end(&b->view);
	if (b->infra)
		iounmap(b->infra);
	if (b->spm)
		iounmap(b->spm);
	memset(b, 0, sizeof(*b));
}

static void board_finish_void(void *ctx)
{
	board_finish(ctx);
}

static int board_prepare(void *ctx, struct vcn_result *r)
{
	struct board_ctx *b = ctx;
	struct device_node *pg = NULL, *infra_np = NULL, *np = NULL, *wdt = NULL;
	struct of_phandle_args ref;
	struct resource sr, ir;
	const char *args, *mode;
	int len = 0, size = 0, ret = -ENODEV;

	memset(b, 0, sizeof(*b));
	if (of_machine_is_compatible("linux,dummy-virt")) {
		vcn_block(r, "board");
		return -ENODEV;
	}
	if (!is_miel() || !of_chosen || !disabled("/consys@18002000") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000") ||
	    !disabled("/scpsys@10001000") || !disabled("/sleep@10006000") ||
	    !disabled("/spmtwam@10006000") || !disabled("/dvfsrc@10012000") ||
	    !disabled("/mtk_lpm") || !miel_spm_safe()) {
		vcn_block(r, "board");
		return -EACCES;
	}
	args = of_get_property(of_chosen, "bootargs", &len);
	mode = of_get_property(of_chosen, "xiaomi,miel-v17-spm-diag", &size);
	if (!slot_b(args, len) || !mode || size != sizeof("manual") ||
	    memcmp(mode, "manual", size)) {
		vcn_block(r, "slot");
		return -EPERM;
	}
	mode = of_get_property(of_chosen, "xiaomi,miel-v21-wifi", &size);
	if (!mode || size != sizeof("manual") || memcmp(mode, "manual", size)) {
		vcn_block(r, "mode");
		return -EPERM;
	}
	pg = of_find_node_by_path("/scpsys@10001000");
	if (!pg || !of_device_is_compatible(pg, "mediatek,scpsys") ||
	    of_address_to_resource(pg, 1, &sr) || resource_type(&sr) != IORESOURCE_MEM ||
	    (sr.flags & (IORESOURCE_DISABLED | IORESOURCE_UNSET)) ||
	    sr.start != 0x10006000 || resource_size(&sr) != SZ_4K) {
		vcn_block(r, "spm");
		goto fail;
	}
	infra_np = of_find_compatible_node(NULL, NULL, "mediatek,infracfg_ao");
	if (!infra_np || of_address_to_resource(infra_np, 0, &ir) ||
	    resource_type(&ir) != IORESOURCE_MEM ||
	    (ir.flags & (IORESOURCE_DISABLED | IORESOURCE_UNSET)) ||
	    ir.start != 0x10001000 || resource_size(&ir) != SZ_4K) {
		vcn_block(r, "infra");
		goto fail;
	}
	np = of_find_node_by_path("/miel-wifi-resources");
	wdt = of_find_node_by_path("/toprgu@10007000");
	if (!np || !wdt || !of_device_is_available(np) || !of_device_is_available(wdt) ||
	    !of_device_is_compatible(np, "xiaomi,miel-v21-wifi-resources") ||
	    !of_device_is_compatible(wdt, "mediatek,mt6785-wdt") ||
	    !of_property_read_bool(wdt, "xiaomi,miel-v21-conn-reset") ||
	    of_property_match_string(np, "reset-names", "mcu") != 0 ||
	    of_property_count_u32_elems(np, "resets") != 2 ||
	    of_parse_phandle_with_args(np, "resets", "#reset-cells", 0, &ref)) {
		vcn_block(r, "reset");
		goto fail;
	}
	ret = ref.np == wdt && ref.args_count == 1 && ref.args[0] == 12 ? 0 : -EINVAL;
	of_node_put(ref.np);
	if (ret) {
		vcn_block(r, "reset");
		goto fail;
	}
	b->rst = of_reset_control_get_exclusive(np, "mcu");
	if (IS_ERR_OR_NULL(b->rst)) {
		b->rst = NULL;
		vcn_block(r, "reset");
		goto fail;
	}
	b->spm = ioremap(sr.start, resource_size(&sr));
	b->infra = ioremap(ir.start, resource_size(&ir));
	if (!b->spm || !b->infra) {
		vcn_block(r, "map");
		goto fail;
	}
	ret = miel_infra_view_begin(&b->view);
	if (ret) {
		vcn_block(r, "owner");
		goto fail;
	}
	b->view_held = true;
	of_node_put(wdt);
	of_node_put(np);
	of_node_put(infra_np);
	of_node_put(pg);
	return 0;
fail:
	of_node_put(wdt);
	of_node_put(np);
	of_node_put(infra_np);
	of_node_put(pg);
	board_finish(b);
	ret = -ENODEV;
	return ret;
}

static void capture390(struct vcn_result *r)
{
	struct vcn_hw hw = {
		.ctx = &board, .prepare = board_prepare, .finish = board_finish_void,
		.rd_spm = board_rd_spm, .rd_infra = board_rd_infra,
		.reset_status = board_reset_status, .snapshot = board_snapshot,
		.wmt_sizes = board_wmt_sizes, .read_vcn = board_read_vcn,
	};

	run_vcn390(&hw, r);
}
#endif

static char sample[256] = "vcn=unavailable";

static const char *status_name(enum vcn_status s)
{
	switch (s) {
	case VCN_OK:
		return "ok";
	case VCN_PROFILE_FAIL:
		return "profile-fail";
	case VCN_VIEW_FAIL:
		return "view-fail";
	case VCN_BLOCKED:
		return "blocked";
	default:
		return "unavailable";
	}
}

static void format390(char *buf, size_t len, const struct vcn_result *r)
{
	u32 xo;

	if (r->status == VCN_UNAVAILABLE) {
		scnprintf(buf, len, "vcn=unavailable");
		return;
	}
	if (r->status == VCN_BLOCKED) {
		scnprintf(buf, len, "vcn=blocked:%s",
			  r->reason ? r->reason : "prepare");
		return;
	}
	if (r->status == VCN_VIEW_FAIL) {
		scnprintf(buf, len, "vcn=view-fail");
		return;
	}
	xo = r->raw[5];
	scnprintf(buf, len,
		  "vcn=%s spm=%u%u:%02x bus=%05x:%05x ccif=%u rst=%d "
		  "v18=%u%u%u wmt=%u:%u prof=%s xo=%u:%u "
		  "raw=%04x:%04x:%04x:%04x:%04x:%04x",
		  status_name(r->status),
		  (r->sta >> 1) & 1, (r->sta2 >> 1) & 1, r->ctl & 0x1f,
		  masked_bus(r->prot0, r->prot1),
		  masked_bus(r->ack0, r->ack1),
		  r->ccif_gated, r->rst,
		  r->v18_req, r->v18_en, r->v18_stb,
		  r->wmt_conn >> 20, r->wmt_wifi >> 20,
		  r->prof_ok ? "ok" : "bad",
		  (xo >> 3) & 3, xo >> 5,
		  r->raw[0], r->raw[1], r->raw[2], r->raw[3], r->raw[4],
		  r->raw[5]);
}

static int show390(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops390 = { .get = show390 };
module_param_cb(state, &ops390, NULL, 0400);

static int __init vcn390_init(void)
{
	struct vcn_result result;

	capture390(&result);
	format390(sample, sizeof(sample), &result);
	return 0;
}

static void __exit vcn390_exit(void) {}
module_init(vcn390_init);
module_exit(vcn390_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur passive VCN18 profile preflight");
