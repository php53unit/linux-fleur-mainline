// SPDX-License-Identifier: GPL-2.0-only
/* Матрица ACK защиты шин CONN с восстановлением защиты на шагах. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>

#define CONN389_PROT0 0x16000u
#define CONN389_PROT1 0x40000u
#define CONN389_OFF 0x12u
#define CONN389_SPIN 2000u

enum conn_status {
	CONN_UNAVAILABLE, CONN_BLOCKED, CONN_OK, CONN_PROT_TIMEOUT,
	CONN_PULSE_TIMEOUT, CONN_RESTORE_TIMEOUT, CONN_CLEAR_ON_TIMEOUT,
	CONN_SAMPLE_FAIL, CONN_REPROTECT_TIMEOUT, CONN_REPROTECT_PARTIAL,
	CONN_VERIFY_FAIL,
};

struct conn_sample {
	u32 sta, sta2, ctl;
	u32 prot0, ack0, prot1, ack1;
};

struct conn_result {
	enum conn_status status;
	const char *reason;
	u32 pre_sta, pre_sta2, pre_ctl;
	u32 pre_prot0, pre_ack0, pre_prot1, pre_ack1;
	u32 mid_prot0, mid_ack0, mid_prot1, mid_ack1;
	struct conn_sample r[4];
	struct conn_sample t[4];
	u32 pulse_sta, pulse_sta2;
	u32 post_sta, post_sta2, post_ctl;
	u32 post_prot0, post_ack0, post_prot1, post_ack1;
	int pre_rst, post_rst;
	int pre_v18, post_v18;
};

struct conn_hw {
	void *ctx;
	int (*prepare)(void *ctx, struct conn_result *r);
	void (*finish)(void *ctx);
	u32 (*rd_spm)(void *ctx, u16 off);
	void (*wr_spm)(void *ctx, u16 off, u32 value);
	u32 (*rd_infra)(void *ctx, u16 off);
	void (*wr_infra)(void *ctx, u16 off, u32 value);
	void (*delay)(void *ctx);
	int (*reset_status)(void *ctx);
	int (*v18_off)(void *ctx);
};

static void conn_block(struct conn_result *r, const char *reason)
{
	r->status = CONN_BLOCKED;
	r->reason = reason;
}

static u32 masked_bus(u32 bank0, u32 bank1)
{
	return (bank0 & CONN389_PROT0) | (bank1 & CONN389_PROT1);
}

static void run_conn389(struct conn_hw *h, struct conn_result *r)
{
	unsigned int i, j, step;
	bool prot_ok = false, pulse_primary = false, pulse_second = false;
	bool clear_all = true, sample_all = true, reprot_all = true;
	bool s2_partial = false, restored = false, cleared = false;
	enum conn_status status;
	u32 key, cg, ctl, cur = 0;
	int rst, v18;
	int step_done = -1;

	memset(r, 0, sizeof(*r));
	r->status = CONN_UNAVAILABLE;
	if (!h || !h->prepare)
		return;
	if (h->prepare(h->ctx, r))
		return;

	key = h->rd_spm(h->ctx, 0x000);
	r->pre_sta = h->rd_spm(h->ctx, 0x16c);
	r->pre_sta2 = h->rd_spm(h->ctx, 0x170);
	r->pre_ctl = h->rd_spm(h->ctx, 0x304);
	r->pre_prot0 = h->rd_infra(h->ctx, 0x220);
	r->pre_ack0 = h->rd_infra(h->ctx, 0x228);
	r->pre_prot1 = h->rd_infra(h->ctx, 0x250);
	r->pre_ack1 = h->rd_infra(h->ctx, 0x258);
	cg = h->rd_infra(h->ctx, 0x0c8);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	v18 = h->v18_off ? h->v18_off(h->ctx) : -EIO;
	r->pre_rst = rst > 0 ? 1 : 0;
	r->pre_v18 = v18 > 0 ? 1 : v18 < 0 ? -1 : 0;
	for (step = 0; step < 4; step++) {
		r->r[step].sta = r->pre_sta;
		r->r[step].sta2 = r->pre_sta2;
		r->r[step].ctl = r->pre_ctl;
	}

	if (!(key & BIT(0))) {
		conn_block(r, "key");
		goto out;
	}
	if (((r->pre_sta >> 1) & 1) || ((r->pre_sta2 >> 1) & 1)) {
		conn_block(r, "power");
		goto out;
	}
	if ((r->pre_ctl & 0x1f) != CONN389_OFF) {
		conn_block(r, "ctl");
		goto out;
	}
	if (masked_bus(r->pre_prot0, r->pre_prot1)) {
		conn_block(r, "prot");
		goto out;
	}
	if (rst != 1) {
		conn_block(r, "reset");
		goto out;
	}
	if (v18 != 1) {
		conn_block(r, "v18");
		goto out;
	}
	if (cg & BIT(24)) {
		conn_block(r, "ccif");
		goto out;
	}

	h->wr_infra(h->ctx, 0x2a0, CONN389_PROT0);
	h->wr_infra(h->ctx, 0x2a8, CONN389_PROT1);
	for (i = 0; i < CONN389_SPIN; i++) {
		u32 a0 = h->rd_infra(h->ctx, 0x228);
		u32 a1 = h->rd_infra(h->ctx, 0x258);

		if ((a0 & CONN389_PROT0) == CONN389_PROT0 &&
		    (a1 & CONN389_PROT1) == CONN389_PROT1) {
			prot_ok = true;
			break;
		}
		if (i + 1 < CONN389_SPIN)
			h->delay(h->ctx);
	}
	r->mid_prot0 = h->rd_infra(h->ctx, 0x220);
	r->mid_ack0 = h->rd_infra(h->ctx, 0x228);
	r->mid_prot1 = h->rd_infra(h->ctx, 0x250);
	r->mid_ack1 = h->rd_infra(h->ctx, 0x258);
	if (!prot_ok) {
		status = CONN_PROT_TIMEOUT;
		goto clear_prot;
	}

	ctl = r->pre_ctl;
	r->pulse_sta = r->pre_sta;
	r->pulse_sta2 = r->pre_sta2;
	h->wr_spm(h->ctx, 0x304, ctl | BIT(2));
	for (i = 0; i < CONN389_SPIN; i++) {
		r->pulse_sta = h->rd_spm(h->ctx, 0x16c);
		if (r->pulse_sta & BIT(1)) {
			pulse_primary = true;
			break;
		}
		if (i + 1 < CONN389_SPIN)
			h->delay(h->ctx);
	}
	if (pulse_primary) {
		h->wr_spm(h->ctx, 0x304, ctl | BIT(2) | BIT(3));
		for (i = 0; i < CONN389_SPIN; i++) {
			r->pulse_sta2 = h->rd_spm(h->ctx, 0x170);
			if (r->pulse_sta2 & BIT(1)) {
				pulse_second = true;
				break;
			}
			if (i + 1 < CONN389_SPIN)
				h->delay(h->ctx);
		}
	}

	/*
	 * При полной защите проходим шаги снятия CLK_DIS, ISO и сброса.
	 * На каждом шаге запросы защиты очищаются на время замера и
	 * возвращаются до следующего изменения линий домена. Частичный
	 * ACK на шаге без изоляции записывается и проверяется после
	 * снятия сброса, прежде чем продолжить возврат.
	 */
	if (pulse_primary && pulse_second) {
		for (step = 0; step < 4; step++) {
			bool clear_on = false, s_ok = true, reprot = false;

			switch (step) {
			case 0:
				cur = ctl | BIT(2) | BIT(3);
				break;
			case 1:
				cur = (ctl | BIT(2) | BIT(3)) & ~BIT(4);
				break;
			case 2:
				cur = (ctl | BIT(2) | BIT(3)) &
				      ~(BIT(4) | BIT(1));
				break;
			default:
				cur = ((ctl | BIT(2) | BIT(3)) &
				       ~(BIT(4) | BIT(1))) | BIT(0);
				break;
			}
			h->wr_spm(h->ctx, 0x304, cur);
			for (j = 0; j < 500; j++)
				h->delay(h->ctx);
			step_done = step;

			if (step == 3) {
				/* На активном шаге защита должна восстановиться. */
				h->wr_infra(h->ctx, 0x2a0, CONN389_PROT0);
				h->wr_infra(h->ctx, 0x2a8, CONN389_PROT1);
				for (i = 0; i < CONN389_SPIN; i++) {
					u32 a0 = h->rd_infra(h->ctx, 0x228);
					u32 a1 = h->rd_infra(h->ctx, 0x258);

					if ((a0 & CONN389_PROT0) == CONN389_PROT0 &&
					    (a1 & CONN389_PROT1) == CONN389_PROT1) {
						reprot = true;
						break;
					}
					if (i + 1 < CONN389_SPIN)
						h->delay(h->ctx);
				}
				r->t[3].prot0 = h->rd_infra(h->ctx, 0x220);
				r->t[3].ack0 = h->rd_infra(h->ctx, 0x228);
				r->t[3].prot1 = h->rd_infra(h->ctx, 0x250);
				r->t[3].ack1 = h->rd_infra(h->ctx, 0x258);
				if (!reprot) {
					reprot_all = false;
					break;
				}
			}
			h->wr_infra(h->ctx, 0x2a4, CONN389_PROT0);
			h->wr_infra(h->ctx, 0x2ac, CONN389_PROT1);
			for (i = 0; i < CONN389_SPIN; i++) {
				u32 p0 = h->rd_infra(h->ctx, 0x220);
				u32 p1 = h->rd_infra(h->ctx, 0x250);

				if (!(p0 & CONN389_PROT0) &&
				    !(p1 & CONN389_PROT1)) {
					clear_on = true;
					break;
				}
				if (i + 1 < CONN389_SPIN)
					h->delay(h->ctx);
			}
			if (!clear_on) {
				clear_all = false;
			} else {
				/* Даём подтверждениям устояться. */
				for (j = 0; j < 10; j++)
					h->delay(h->ctx);
				r->r[step].sta = h->rd_spm(h->ctx, 0x16c);
				r->r[step].sta2 = h->rd_spm(h->ctx, 0x170);
				r->r[step].ctl = h->rd_spm(h->ctx, 0x304);
				r->r[step].prot0 = h->rd_infra(h->ctx, 0x220);
				r->r[step].ack0 = h->rd_infra(h->ctx, 0x228);
				r->r[step].prot1 = h->rd_infra(h->ctx, 0x250);
				r->r[step].ack1 = h->rd_infra(h->ctx, 0x258);
				s_ok = ((r->r[step].sta & BIT(1)) &&
					(r->r[step].sta2 & BIT(1)) &&
					(r->r[step].ctl & 0x1f) ==
						(cur & 0x1f) &&
					masked_bus(r->r[step].prot0,
						   r->r[step].prot1) == 0);
				if (!s_ok)
					sample_all = false;
			}
			/* Возвращаем защиту до следующего шага и возврата. */
			h->wr_infra(h->ctx, 0x2a0, CONN389_PROT0);
			h->wr_infra(h->ctx, 0x2a8, CONN389_PROT1);
			reprot = false;
			for (i = 0; i < CONN389_SPIN; i++) {
				u32 a0 = h->rd_infra(h->ctx, 0x228);
				u32 a1 = h->rd_infra(h->ctx, 0x258);

				if ((a0 & CONN389_PROT0) == CONN389_PROT0 &&
				    (a1 & CONN389_PROT1) == CONN389_PROT1) {
					reprot = true;
					break;
				}
				if (i + 1 < CONN389_SPIN)
					h->delay(h->ctx);
			}
			r->t[step].prot0 = h->rd_infra(h->ctx, 0x220);
			r->t[step].ack0 = h->rd_infra(h->ctx, 0x228);
			r->t[step].prot1 = h->rd_infra(h->ctx, 0x250);
			r->t[step].ack1 = h->rd_infra(h->ctx, 0x258);
			if (!reprot) {
				if (step == 2)
					s2_partial = true;
				else
					reprot_all = false;
			}
			if (!clear_on || !s_ok)
				break;
			if (!reprot && step != 2)
				break;
		}
	}

	if (pulse_primary && pulse_second && step_done >= 0) {
		/*
		 * Обратный порядок от состояния последнего замера:
		 * сначала изоляция и сброс, затем CLK_DIS, затем питание.
		 */
		if (step_done == 3) {
			cur |= BIT(1);
			h->wr_spm(h->ctx, 0x304, cur);
			cur &= ~BIT(0);
			h->wr_spm(h->ctx, 0x304, cur);
		}
		if (step_done == 2) {
			cur |= BIT(1);
			h->wr_spm(h->ctx, 0x304, cur);
		}
		if (step_done >= 1) {
			cur |= BIT(4);
			h->wr_spm(h->ctx, 0x304, cur);
			h->delay(h->ctx);
		}
		cur &= ~BIT(2);
		h->wr_spm(h->ctx, 0x304, cur);
		cur &= ~BIT(3);
		h->wr_spm(h->ctx, 0x304, cur);
	} else {
		/* Питание не подтверждено: возвращаем прежние биты. */
		h->wr_spm(h->ctx, 0x304, ctl);
	}
	for (i = 0; i < CONN389_SPIN; i++) {
		r->post_sta = h->rd_spm(h->ctx, 0x16c);
		r->post_sta2 = h->rd_spm(h->ctx, 0x170);
		r->post_ctl = h->rd_spm(h->ctx, 0x304);
		if (!(r->post_sta & BIT(1)) && !(r->post_sta2 & BIT(1)) &&
		    (r->post_ctl & 0x1f) == (ctl & 0x1f)) {
			restored = true;
			break;
		}
		if (i + 1 < CONN389_SPIN)
			h->delay(h->ctx);
	}
	if (!restored)
		status = CONN_RESTORE_TIMEOUT;
	else if (!pulse_primary || !pulse_second)
		status = CONN_PULSE_TIMEOUT;
	else if (!clear_all)
		status = CONN_CLEAR_ON_TIMEOUT;
	else if (!sample_all)
		status = CONN_SAMPLE_FAIL;
	else if (!reprot_all)
		status = CONN_REPROTECT_TIMEOUT;
	else if (s2_partial)
		status = CONN_REPROTECT_PARTIAL;
	else
		status = CONN_OK;

clear_prot:
	if (!prot_ok)
		status = CONN_PROT_TIMEOUT;
	h->wr_infra(h->ctx, 0x2a4, CONN389_PROT0);
	h->wr_infra(h->ctx, 0x2ac, CONN389_PROT1);
	for (i = 0; i < CONN389_SPIN; i++) {
		u32 p0 = h->rd_infra(h->ctx, 0x220);
		u32 p1 = h->rd_infra(h->ctx, 0x250);

		if (!(p0 & CONN389_PROT0) && !(p1 & CONN389_PROT1)) {
			cleared = true;
			break;
		}
		if (i + 1 < CONN389_SPIN)
			h->delay(h->ctx);
	}
	if (!cleared)
		status = CONN_VERIFY_FAIL;
	r->post_sta = h->rd_spm(h->ctx, 0x16c);
	r->post_sta2 = h->rd_spm(h->ctx, 0x170);
	r->post_ctl = h->rd_spm(h->ctx, 0x304);
	r->post_prot0 = h->rd_infra(h->ctx, 0x220);
	r->post_ack0 = h->rd_infra(h->ctx, 0x228);
	r->post_prot1 = h->rd_infra(h->ctx, 0x250);
	r->post_ack1 = h->rd_infra(h->ctx, 0x258);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	v18 = h->v18_off ? h->v18_off(h->ctx) : -EIO;
	r->post_rst = rst > 0 ? 1 : 0;
	r->post_v18 = v18 > 0 ? 1 : v18 < 0 ? -1 : 0;
	if (rst != 1 || v18 != 1)
		status = CONN_VERIFY_FAIL;
	r->status = status;
out:
	h->finish(h->ctx);
}

#ifdef VIRT389
#include "mock389.h"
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

static void board_wr_spm(void *ctx, u16 off, u32 value)
{
	struct board_ctx *b = ctx;

	writel(value, b->spm + off);
}

static u32 board_rd_infra(void *ctx, u16 off)
{
	struct board_ctx *b = ctx;

	return readl(b->infra + off);
}

static void board_wr_infra(void *ctx, u16 off, u32 value)
{
	struct board_ctx *b = ctx;

	writel(value, b->infra + off);
}

static void board_delay(void *ctx)
{
	udelay(10);
}

static int board_reset_status(void *ctx)
{
	struct board_ctx *b = ctx;

	return reset_control_status(b->rst);
}

static int board_v18_off(void *ctx)
{
	struct miel_supply s;
	int ret;

	(void)ctx;
	ret = miel_pwrap_snapshot(&s);
	if (ret)
		return ret;
	return s.request.vcn18 == 0 && s.status18 == 0 ? 1 : 0;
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

static int board_prepare(void *ctx, struct conn_result *r)
{
	struct board_ctx *b = ctx;
	struct device_node *pg = NULL, *infra_np = NULL, *np = NULL, *wdt = NULL;
	struct of_phandle_args ref;
	struct resource sr, ir;
	const char *args, *mode;
	int len = 0, size = 0, ret = -ENODEV;

	memset(b, 0, sizeof(*b));
	if (of_machine_is_compatible("linux,dummy-virt")) {
		conn_block(r, "board");
		return -ENODEV;
	}
	if (!is_miel() || !of_chosen || !disabled("/consys@18002000") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000") ||
	    !disabled("/scpsys@10001000") || !disabled("/sleep@10006000") ||
	    !disabled("/spmtwam@10006000") || !disabled("/dvfsrc@10012000") ||
	    !disabled("/mtk_lpm") || !miel_spm_safe()) {
		conn_block(r, "board");
		return -EACCES;
	}
	args = of_get_property(of_chosen, "bootargs", &len);
	mode = of_get_property(of_chosen, "xiaomi,miel-v17-spm-diag", &size);
	if (!slot_b(args, len) || !mode || size != sizeof("manual") ||
	    memcmp(mode, "manual", size)) {
		conn_block(r, "slot");
		return -EPERM;
	}
	pg = of_find_node_by_path("/scpsys@10001000");
	if (!pg || !of_device_is_compatible(pg, "mediatek,scpsys") ||
	    of_address_to_resource(pg, 1, &sr) || resource_type(&sr) != IORESOURCE_MEM ||
	    (sr.flags & (IORESOURCE_DISABLED | IORESOURCE_UNSET)) ||
	    sr.start != 0x10006000 || resource_size(&sr) != SZ_4K) {
		conn_block(r, "spm");
		goto fail;
	}
	infra_np = of_find_compatible_node(NULL, NULL, "mediatek,infracfg_ao");
	if (!infra_np || of_address_to_resource(infra_np, 0, &ir) ||
	    resource_type(&ir) != IORESOURCE_MEM ||
	    (ir.flags & (IORESOURCE_DISABLED | IORESOURCE_UNSET)) ||
	    ir.start != 0x10001000 || resource_size(&ir) != SZ_4K) {
		conn_block(r, "infra");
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
		conn_block(r, "reset");
		goto fail;
	}
	ret = ref.np == wdt && ref.args_count == 1 && ref.args[0] == 12 ? 0 : -EINVAL;
	of_node_put(ref.np);
	if (ret) {
		conn_block(r, "reset");
		goto fail;
	}
	b->rst = of_reset_control_get_exclusive(np, "mcu");
	if (IS_ERR_OR_NULL(b->rst)) {
		b->rst = NULL;
		conn_block(r, "reset");
		goto fail;
	}
	b->spm = ioremap(sr.start, resource_size(&sr));
	b->infra = ioremap(ir.start, resource_size(&ir));
	if (!b->spm || !b->infra) {
		conn_block(r, "map");
		goto fail;
	}
	ret = miel_infra_view_begin(&b->view);
	if (ret) {
		conn_block(r, "owner");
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

static void capture389(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = &board, .prepare = board_prepare, .finish = board_finish_void,
		.rd_spm = board_rd_spm, .wr_spm = board_wr_spm,
		.rd_infra = board_rd_infra, .wr_infra = board_wr_infra,
		.delay = board_delay, .reset_status = board_reset_status,
		.v18_off = board_v18_off,
	};

	run_conn389(&hw, r);
}
#endif

static char sample[320] = "conn=unavailable";

static const char *status_name(enum conn_status s)
{
	switch (s) {
	case CONN_OK:
		return "ok";
	case CONN_PROT_TIMEOUT:
		return "prot-timeout";
	case CONN_PULSE_TIMEOUT:
		return "pulse-timeout";
	case CONN_RESTORE_TIMEOUT:
		return "restore-timeout";
	case CONN_CLEAR_ON_TIMEOUT:
		return "clear-on-timeout";
	case CONN_SAMPLE_FAIL:
		return "sample-fail";
	case CONN_REPROTECT_TIMEOUT:
		return "reprotect-timeout";
	case CONN_REPROTECT_PARTIAL:
		return "reprotect-partial";
	case CONN_VERIFY_FAIL:
		return "verify-fail";
	case CONN_BLOCKED:
		return "blocked";
	default:
		return "unavailable";
	}
}

static const char *v18_name(int state)
{
	if (state > 0)
		return "off";
	if (state == 0)
		return "on";
	return "unknown";
}

static void format389(char *buf, size_t len, const struct conn_result *r)
{
	if (r->status == CONN_UNAVAILABLE) {
		scnprintf(buf, len, "conn=unavailable");
		return;
	}
	if (r->status == CONN_BLOCKED) {
		scnprintf(buf, len, "conn=blocked:%s", r->reason ? r->reason : "prepare");
		return;
	}
	scnprintf(buf, len,
		  "conn=%s pre=%u%u:%02x pulse=%u%u mid=%05x:%05x "
		  "r0=%u%u:%02x:%05x:%05x r1=%u%u:%02x:%05x:%05x "
		  "r2=%u%u:%02x:%05x:%05x r3=%u%u:%02x:%05x:%05x "
		  "t0=%05x:%05x t1=%05x:%05x t2=%05x:%05x t3=%05x:%05x "
		  "post=%u%u:%02x bus=%05x:%05x~%05x:%05x "
		  "rst=%d:%d v18=%s:%s",
		  status_name(r->status),
		  (r->pre_sta >> 1) & 1, (r->pre_sta2 >> 1) & 1, r->pre_ctl & 0x1f,
		  (r->pulse_sta >> 1) & 1, (r->pulse_sta2 >> 1) & 1,
		  masked_bus(r->mid_prot0, r->mid_prot1), masked_bus(r->mid_ack0, r->mid_ack1),
		  (r->r[0].sta >> 1) & 1, (r->r[0].sta2 >> 1) & 1,
		  r->r[0].ctl & 0x1f,
		  masked_bus(r->r[0].prot0, r->r[0].prot1),
		  masked_bus(r->r[0].ack0, r->r[0].ack1),
		  (r->r[1].sta >> 1) & 1, (r->r[1].sta2 >> 1) & 1,
		  r->r[1].ctl & 0x1f,
		  masked_bus(r->r[1].prot0, r->r[1].prot1),
		  masked_bus(r->r[1].ack0, r->r[1].ack1),
		  (r->r[2].sta >> 1) & 1, (r->r[2].sta2 >> 1) & 1,
		  r->r[2].ctl & 0x1f,
		  masked_bus(r->r[2].prot0, r->r[2].prot1),
		  masked_bus(r->r[2].ack0, r->r[2].ack1),
		  (r->r[3].sta >> 1) & 1, (r->r[3].sta2 >> 1) & 1,
		  r->r[3].ctl & 0x1f,
		  masked_bus(r->r[3].prot0, r->r[3].prot1),
		  masked_bus(r->r[3].ack0, r->r[3].ack1),
		  masked_bus(r->t[0].prot0, r->t[0].prot1),
		  masked_bus(r->t[0].ack0, r->t[0].ack1),
		  masked_bus(r->t[1].prot0, r->t[1].prot1),
		  masked_bus(r->t[1].ack0, r->t[1].ack1),
		  masked_bus(r->t[2].prot0, r->t[2].prot1),
		  masked_bus(r->t[2].ack0, r->t[2].ack1),
		  masked_bus(r->t[3].prot0, r->t[3].prot1),
		  masked_bus(r->t[3].ack0, r->t[3].ack1),
		  (r->post_sta >> 1) & 1, (r->post_sta2 >> 1) & 1, r->post_ctl & 0x1f,
		  masked_bus(r->pre_prot0, r->pre_prot1), masked_bus(r->pre_ack0, r->pre_ack1),
		  masked_bus(r->post_prot0, r->post_prot1), masked_bus(r->post_ack0, r->post_ack1),
		  r->pre_rst, r->post_rst, v18_name(r->pre_v18), v18_name(r->post_v18));
}

static int show389(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops389 = { .get = show389 };
module_param_cb(state, &ops389, NULL, 0400);

static int __init conn389_init(void)
{
	struct conn_result result;

	capture389(&result);
	format389(sample, sizeof(sample), &result);
	return 0;
}

static void __exit conn389_exit(void) {}
module_init(conn389_init);
module_exit(conn389_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur CONN ACK matrix by control lines");
