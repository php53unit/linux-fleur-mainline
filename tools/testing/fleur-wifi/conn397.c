// SPDX-License-Identifier: GPL-2.0-only
/* VCN18 удерживается включённым во время изолированного цикла CONN. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>

#define CONN397_PROT0 0x16000u
#define CONN397_PROT1 0x40000u
#define CONN397_OFF 0x12u
#define CONN397_SPIN 2000u

enum conn_status {
	CONN_UNAVAILABLE, CONN_BLOCKED, CONN_OK, CONN_PROT_TIMEOUT,
	CONN_V18_ON_FAIL, CONN_V18_VERIFY_FAIL, CONN_PULSE_TIMEOUT,
	CONN_PWR_FAIL, CONN_ACT_FAIL, CONN_CLEAR_ON_TIMEOUT,
	CONN_REL_FAIL, CONN_MCU_PRE_FAIL, CONN_MCU_DEASSERT_FAIL,
	CONN_MCU_TIMEOUT, CONN_MCU_FAULT, CONN_MCU_ASSERT_FAIL,
	CONN_REPROTECT_TIMEOUT, CONN_RESTORE_TIMEOUT,
	CONN_V18_OFF_FAIL, CONN_VERIFY_FAIL,
};

struct conn397_sample {
	u8 req, en, stb;
};

struct conn_result {
	enum conn_status status;
	const char *reason;
	u32 pre_sta, pre_sta2, pre_ctl;
	u32 pre_prot, pre_ack, mid_prot, mid_ack;
	u32 pulse_sta, pulse_sta2;
	u32 pwr_sta, pwr_sta2, pwr_ctl, pwr_prot, pwr_ack;
	u32 act_sta, act_sta2, act_ctl, act_prot, act_ack;
	u32 rel_sta, rel_sta2, rel_ctl, rel_prot, rel_ack;
	u32 reprot_prot, reprot_ack;
	u32 mcu_pre, mcu_post;
	u8 mcu_polls;
	int mcu_deassert_rst, mcu_assert_rst;
	u32 rest_sta, rest_sta2, rest_ctl;
	u32 post_sta, post_sta2, post_ctl, post_prot, post_ack;
	u8 v18_pre, v18_on, v18_pwr, v18_act, v18_rel, v18_rest, v18_final;
	int pre_rst, post_rst;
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
	int (*bindings)(void *ctx);
	int (*v18_snapshot)(void *ctx, struct conn397_sample *s);
	int (*v18_switch)(void *ctx, bool on);
	void (*settle)(void *ctx);
	u32 (*rd_mcu)(void *ctx);
	int (*mcu_set)(void *ctx, bool asserted);
	void (*poll_delay)(void *ctx);
};

static void conn_block(struct conn_result *r, const char *reason)
{
	r->status = CONN_BLOCKED;
	r->reason = reason;
}

static u32 masked_bus(u32 bank0, u32 bank1)
{
	return (bank0 & CONN397_PROT0) | (bank1 & CONN397_PROT1);
}

static u8 sample_bits(const struct conn397_sample *s)
{
	return (s->req ? 4 : 0) | (s->en ? 2 : 0) | (s->stb ? 1 : 0);
}

static void run_conn397(struct conn_hw *h, struct conn_result *r)
{
	struct conn397_sample s;
	unsigned int i, j;
	bool prot_written = false, prot_ok = false, v18_on = false;
	bool started = false, second_written = false, restored = false;
	bool cleared = false, active_cleared = false;
	bool v18_final_read = false, act_started = false;
	u32 key, cg, ctl, act, back, post_cg;
	int rst, ret;
	enum conn_status status = CONN_UNAVAILABLE;

	memset(r, 0, sizeof(*r));
	r->status = CONN_UNAVAILABLE;
	r->mcu_deassert_rst = -1;
	r->mcu_assert_rst = -1;
	if (!h || !h->prepare || !h->rd_spm || !h->wr_spm || !h->rd_infra ||
	    !h->wr_infra || !h->v18_snapshot || !h->v18_switch ||
	    !h->rd_mcu || !h->mcu_set || !h->poll_delay)
		return;
	if (h->prepare(h->ctx, r))
		return;

	key = h->rd_spm(h->ctx, 0x000);
	r->pre_sta = h->rd_spm(h->ctx, 0x16c);
	r->pre_sta2 = h->rd_spm(h->ctx, 0x170);
	r->pre_ctl = h->rd_spm(h->ctx, 0x304);
	r->pre_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				 h->rd_infra(h->ctx, 0x250));
	r->pre_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				h->rd_infra(h->ctx, 0x258));
	cg = h->rd_infra(h->ctx, 0x0c8);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;

	if (!(key & BIT(0))) {
		conn_block(r, "key");
		goto out;
	}
	if ((r->pre_sta & BIT(1)) || (r->pre_sta2 & BIT(1))) {
		conn_block(r, "power");
		goto out;
	}
	if ((r->pre_ctl & 0x1f) != CONN397_OFF) {
		conn_block(r, "ctl");
		goto out;
	}
	if (r->pre_prot) {
		conn_block(r, "prot");
		goto out;
	}
	if (rst != 1) {
		conn_block(r, "rst");
		goto out;
	}
	if (h->v18_snapshot(h->ctx, &s)) {
		conn_block(r, "pmic");
		goto out;
	}
	r->v18_pre = sample_bits(&s);
	if (r->v18_pre) {
		conn_block(r, "v18");
		goto out;
	}
	if (cg & BIT(24)) {
		conn_block(r, "ccif");
		goto out;
	}
	if (h->bindings && h->bindings(h->ctx)) {
		conn_block(r, "prov");
		goto out;
	}
	r->pre_rst = 1;

	/* Защита шин ставится при выключенном домене. */
	h->wr_infra(h->ctx, 0x2a0, CONN397_PROT0);
	h->wr_infra(h->ctx, 0x2a8, CONN397_PROT1);
	prot_written = true;
	for (i = 0; i < CONN397_SPIN; i++) {
		u32 a0 = h->rd_infra(h->ctx, 0x228);
		u32 a1 = h->rd_infra(h->ctx, 0x258);

		if ((a0 & CONN397_PROT0) == CONN397_PROT0 &&
		    (a1 & CONN397_PROT1) == CONN397_PROT1) {
			prot_ok = true;
			break;
		}
		if (i + 1 < CONN397_SPIN)
			h->delay(h->ctx);
	}
	r->mid_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				 h->rd_infra(h->ctx, 0x250));
	r->mid_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				h->rd_infra(h->ctx, 0x258));
	if (!prot_ok) {
		status = CONN_PROT_TIMEOUT;
		goto clear_prot;
	}

	ret = h->v18_switch(h->ctx, true);
	if (ret) {
		status = CONN_V18_ON_FAIL;
		goto clear_prot;
	}
	v18_on = true;
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || sample_bits(&s) != 7) {
		status = CONN_V18_VERIFY_FAIL;
		goto clear_prot;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || sample_bits(&s) != 7) {
		status = CONN_V18_VERIFY_FAIL;
		goto clear_prot;
	}
	r->v18_on = 7;
	if ((h->rd_spm(h->ctx, 0x16c) & BIT(1)) ||
	    (h->rd_spm(h->ctx, 0x170) & BIT(1)) ||
	    (h->rd_spm(h->ctx, 0x304) & 0x1f) != CONN397_OFF ||
	    masked_bus(h->rd_infra(h->ctx, 0x228),
		       h->rd_infra(h->ctx, 0x258)) != 0x56000) {
		status = CONN_V18_VERIFY_FAIL;
		goto clear_prot;
	}

	/* Изолированный подъём питания: PWR_ON, затем PWR_ON_2ND. */
	ctl = r->pre_ctl;
	r->pulse_sta = r->pre_sta;
	r->pulse_sta2 = r->pre_sta2;
	h->wr_spm(h->ctx, 0x304, ctl | BIT(2));
	started = true;
	for (i = 0; i < CONN397_SPIN; i++) {
		r->pulse_sta = h->rd_spm(h->ctx, 0x16c);
		if (r->pulse_sta & BIT(1))
			break;
		if (i + 1 < CONN397_SPIN)
			h->delay(h->ctx);
	}
	if (r->pulse_sta & BIT(1)) {
		h->wr_spm(h->ctx, 0x304, ctl | BIT(2) | BIT(3));
		second_written = true;
		for (i = 0; i < CONN397_SPIN; i++) {
			r->pulse_sta2 = h->rd_spm(h->ctx, 0x170);
			if (r->pulse_sta2 & BIT(1))
				break;
			if (i + 1 < CONN397_SPIN)
				h->delay(h->ctx);
		}
	} else {
		r->pulse_sta2 = 0;
	}
	if (!(r->pulse_sta & BIT(1)) || !(r->pulse_sta2 & BIT(1))) {
		status = CONN_PULSE_TIMEOUT;
		goto restore_power;
	}

	/* Подтверждение изолированного состояния 0x1e перед снятием линий. */
	r->pwr_sta = h->rd_spm(h->ctx, 0x16c);
	r->pwr_sta2 = h->rd_spm(h->ctx, 0x170);
	r->pwr_ctl = h->rd_spm(h->ctx, 0x304);
	r->pwr_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				 h->rd_infra(h->ctx, 0x250));
	r->pwr_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				h->rd_infra(h->ctx, 0x258));
	if (h->v18_snapshot(h->ctx, &s)) {
		status = CONN_PWR_FAIL;
		goto restore_power;
	}
	r->v18_pwr = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!(r->pwr_sta & BIT(1)) || !(r->pwr_sta2 & BIT(1)) ||
	    (r->pwr_ctl & 0x1f) != 0x1e || r->pwr_prot != 0x56000 ||
	    r->pwr_ack != 0x56000 || r->v18_pwr != 7 || rst != 1 ||
	    (h->rd_infra(h->ctx, 0x0c8) & BIT(24))) {
		status = CONN_PWR_FAIL;
		goto restore_power;
	}

	/* Снятие CLK_DIS, изоляции и сброса домена под полной защитой. */
	act = ctl | BIT(2) | BIT(3);
	act &= ~BIT(4);
	h->wr_spm(h->ctx, 0x304, act);
	act &= ~BIT(1);
	h->wr_spm(h->ctx, 0x304, act);
	act |= BIT(0);
	h->wr_spm(h->ctx, 0x304, act);
	act_started = true;
	for (i = 0; i < 500; i++)
		h->delay(h->ctx);

	r->act_sta = h->rd_spm(h->ctx, 0x16c);
	r->act_sta2 = h->rd_spm(h->ctx, 0x170);
	r->act_ctl = h->rd_spm(h->ctx, 0x304);
	r->act_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				 h->rd_infra(h->ctx, 0x250));
	r->act_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				h->rd_infra(h->ctx, 0x258));
	if (h->v18_snapshot(h->ctx, &s)) {
		status = CONN_ACT_FAIL;
		goto restore_act;
	}
	r->v18_act = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!(r->act_sta & BIT(1)) || !(r->act_sta2 & BIT(1)) ||
	    (r->act_ctl & 0x1f) != 0x0d || r->act_prot != 0x56000 ||
	    r->act_ack != 0x56000 || r->v18_act != 7 || rst != 1 ||
	    (h->rd_infra(h->ctx, 0x0c8) & BIT(24))) {
		status = CONN_ACT_FAIL;
		goto restore_act;
	}
	status = CONN_OK;

	/* Снимаем защиту шин на подтверждённом активном домене и
	 * проверяем ACK 00000, затем обязательно возвращаем защиту до
	 * обратного порядка и снятия питания. */
	h->wr_infra(h->ctx, 0x2a4, CONN397_PROT0);
	h->wr_infra(h->ctx, 0x2ac, CONN397_PROT1);
	for (i = 0; i < CONN397_SPIN; i++) {
		u32 p0 = h->rd_infra(h->ctx, 0x220);
		u32 p1 = h->rd_infra(h->ctx, 0x250);

		if (!(p0 & CONN397_PROT0) && !(p1 & CONN397_PROT1)) {
			active_cleared = true;
			break;
		}
		if (i + 1 < CONN397_SPIN)
			h->delay(h->ctx);
	}
	for (j = 0; j < 10; j++)
		h->delay(h->ctx);
	r->rel_sta = h->rd_spm(h->ctx, 0x16c);
	r->rel_sta2 = h->rd_spm(h->ctx, 0x170);
	r->rel_ctl = h->rd_spm(h->ctx, 0x304);
	r->rel_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				 h->rd_infra(h->ctx, 0x250));
	r->rel_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				h->rd_infra(h->ctx, 0x258));
	if (h->v18_snapshot(h->ctx, &s))
		r->v18_rel = 0;
	else
		r->v18_rel = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!active_cleared)
		status = CONN_CLEAR_ON_TIMEOUT;
	else if (!(r->rel_sta & BIT(1)) || !(r->rel_sta2 & BIT(1)) ||
		 (r->rel_ctl & 0x1f) != 0x0d || r->rel_prot ||
		 r->rel_ack != 0 || r->v18_rel != 7 || rst != 1 ||
		 (h->rd_infra(h->ctx, 0x0c8) & BIT(24)))
		status = CONN_REL_FAIL;

	/* Первое снятие сброса MCU: только после подтверждённых 0x0d,
	 * VCN18=111 и снятой защиты шин. COM_REG0 читается до и после;
	 * перед любым выключением сброс MCU обязан быть возвращён. */
	if (status == CONN_OK && active_cleared) {
		u32 a, b;
		int rc, st;

		a = h->rd_mcu(h->ctx);
		h->delay(h->ctx);
		b = h->rd_mcu(h->ctx);
		r->mcu_pre = a;
		if (a != b || a == U32_MAX || a == 0xdeadfeed ||
		    h->reset_status(h->ctx) != 1) {
			status = CONN_MCU_PRE_FAIL;
		} else {
			rc = h->mcu_set(h->ctx, false);
			st = h->reset_status(h->ctx);
			r->mcu_deassert_rst = st > 0 ? 1 : st < 0 ? -1 : 0;
			if (rc || st != 0) {
				status = CONN_MCU_DEASSERT_FAIL;
				rc = h->mcu_set(h->ctx, true);
				st = h->reset_status(h->ctx);
				r->mcu_assert_rst = st > 0 ? 1 : st < 0 ? -1 : 0;
				if (rc || st != 1)
					status = CONN_MCU_ASSERT_FAIL;
			} else {
				for (i = 0; i < 42; i++) {
					r->mcu_post = h->rd_mcu(h->ctx);
					r->mcu_polls = i + 1;
					if (r->mcu_post == 0x1d1e)
						break;
					if (r->mcu_post == U32_MAX ||
					    r->mcu_post == 0xdeadfeed) {
						status = CONN_MCU_FAULT;
						break;
					}
					if (i + 1 < 42)
						h->poll_delay(h->ctx);
				}
				if (r->mcu_post == 0x1d1e) {
					if (status == CONN_OK)
						status = CONN_OK;
				} else if (status == CONN_OK) {
					status = CONN_MCU_TIMEOUT;
				}
				if (h->reset_status(h->ctx) != 0 &&
				    status == CONN_OK)
					status = CONN_MCU_DEASSERT_FAIL;
				rc = h->mcu_set(h->ctx, true);
				st = h->reset_status(h->ctx);
				r->mcu_assert_rst = st > 0 ? 1 : st < 0 ? -1 : 0;
				if (rc || st != 1)
					status = CONN_MCU_ASSERT_FAIL;
			}
		}
		if (status == CONN_MCU_ASSERT_FAIL)
			goto final_read;
	}

	h->wr_infra(h->ctx, 0x2a0, CONN397_PROT0);
	h->wr_infra(h->ctx, 0x2a8, CONN397_PROT1);
	for (i = 0; i < CONN397_SPIN; i++) {
		u32 a0 = h->rd_infra(h->ctx, 0x228);
		u32 a1 = h->rd_infra(h->ctx, 0x258);

		if ((a0 & CONN397_PROT0) == CONN397_PROT0 &&
		    (a1 & CONN397_PROT1) == CONN397_PROT1)
			break;
		if (i + 1 < CONN397_SPIN)
			h->delay(h->ctx);
	}
	r->reprot_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				    h->rd_infra(h->ctx, 0x250));
	r->reprot_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				   h->rd_infra(h->ctx, 0x258));
	if ((r->reprot_prot != 0x56000 || r->reprot_ack != 0x56000) &&
	    status == CONN_OK)
		status = CONN_REPROTECT_TIMEOUT;
	goto restore_act;

restore_act:
	/* Обратный порядок: ISO=1, PWR_RST_B=0, CLK_DIS=1, затем питание. */
	back = ctl | BIT(2) | BIT(3);
	back &= ~BIT(4);
	back &= ~BIT(1);
	back |= BIT(0);
	back |= BIT(1);
	h->wr_spm(h->ctx, 0x304, back);
	back &= ~BIT(0);
	h->wr_spm(h->ctx, 0x304, back);
	back |= BIT(4);
	h->wr_spm(h->ctx, 0x304, back);
	h->delay(h->ctx);
	back &= ~BIT(2);
	h->wr_spm(h->ctx, 0x304, back);
	back &= ~BIT(3);
	h->wr_spm(h->ctx, 0x304, back);
	second_written = false;
	goto wait_restore;

restore_power:
	if (second_written)
		h->wr_spm(h->ctx, 0x304, ctl | BIT(3));
	if (started)
		h->wr_spm(h->ctx, 0x304, ctl);
	second_written = false;

wait_restore:
	for (i = 0; i < CONN397_SPIN; i++) {
		r->rest_sta = h->rd_spm(h->ctx, 0x16c);
		r->rest_sta2 = h->rd_spm(h->ctx, 0x170);
		r->rest_ctl = h->rd_spm(h->ctx, 0x304);
		if (!(r->rest_sta & BIT(1)) && !(r->rest_sta2 & BIT(1)) &&
		    (r->rest_ctl & 0x1f) == (ctl & 0x1f)) {
			restored = true;
			break;
		}
		if (i + 1 < CONN397_SPIN)
			h->delay(h->ctx);
	}
	if (!restored) {
		status = CONN_RESTORE_TIMEOUT;
		goto final_read;
	}
	if (h->v18_snapshot(h->ctx, &s)) {
		if (status == CONN_OK)
			status = CONN_V18_VERIFY_FAIL;
		goto clear_prot;
	}
	r->v18_rest = sample_bits(&s);
	if (r->v18_rest != 7 && status == CONN_OK)
		status = CONN_V18_VERIFY_FAIL;
	(void)act_started;
	goto clear_prot;

clear_prot:
	if (prot_written) {
		h->wr_infra(h->ctx, 0x2a4, CONN397_PROT0);
		h->wr_infra(h->ctx, 0x2ac, CONN397_PROT1);
		for (i = 0; i < CONN397_SPIN; i++) {
			u32 p0 = h->rd_infra(h->ctx, 0x220);
			u32 p1 = h->rd_infra(h->ctx, 0x250);

			if (!(p0 & CONN397_PROT0) &&
			    !(p1 & CONN397_PROT1)) {
				cleared = true;
				break;
			}
			if (i + 1 < CONN397_SPIN)
				h->delay(h->ctx);
		}
		if (!cleared && status == CONN_OK)
			status = CONN_VERIFY_FAIL;
	}
	if (v18_on) {
		if (h->settle)
			h->settle(h->ctx);
		ret = h->v18_switch(h->ctx, false);
		if (ret) {
			if (status == CONN_OK)
				status = CONN_V18_OFF_FAIL;
		} else {
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s)) {
				if (status == CONN_OK)
					status = CONN_V18_OFF_FAIL;
			} else {
				r->v18_final = sample_bits(&s);
				v18_final_read = true;
				if (r->v18_final != 0 && status == CONN_OK)
					status = CONN_V18_OFF_FAIL;
			}
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s) ||
			    sample_bits(&s) != 0) {
				if (status == CONN_OK)
					status = CONN_V18_OFF_FAIL;
			} else {
				r->v18_final = 0;
				v18_final_read = true;
			}
		}
	}
	goto final_read;

final_read:
	r->post_sta = h->rd_spm(h->ctx, 0x16c);
	r->post_sta2 = h->rd_spm(h->ctx, 0x170);
	r->post_ctl = h->rd_spm(h->ctx, 0x304);
	r->post_prot = masked_bus(h->rd_infra(h->ctx, 0x220),
				  h->rd_infra(h->ctx, 0x250));
	r->post_ack = masked_bus(h->rd_infra(h->ctx, 0x228),
				 h->rd_infra(h->ctx, 0x258));
	r->post_rst = h->reset_status ?
		(h->reset_status(h->ctx) > 0 ? 1 : 0) : -1;
	post_cg = h->rd_infra(h->ctx, 0x0c8);
	if (!v18_final_read && !h->v18_snapshot(h->ctx, &s))
		r->v18_final = sample_bits(&s);
	if (status == CONN_OK) {
		if ((r->post_sta & BIT(1)) || (r->post_sta2 & BIT(1)) ||
		    (r->post_ctl & 0x1f) != CONN397_OFF ||
		    r->post_prot || r->post_ack != 0x50000 ||
		    r->post_rst != 1 || (post_cg & BIT(24)) ||
		    r->v18_final != 0)
			status = CONN_VERIFY_FAIL;
	}
	r->status = status;
out:
	h->finish(h->ctx);
}

#ifdef VIRT397
#include "mock397.h"
#else
#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/sizes.h>
#include <linux/delay.h>
#include <linux/reset.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>
#include <linux/of_address.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
#include "board.h"
#include "slot-b.h"
#include "layout.h"
#include "view.h"
#include "miel-pwrap.h"
#include "pulse393-api.h"

struct board_ctx {
	void __iomem *spm;
	void __iomem *infra;
	void __iomem *mcu;
	bool mcu_region;
	struct miel_view view;
	struct reset_control *rst;
	bool view_held;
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
	(void)ctx;
	udelay(10);
}

static int board_reset_status(void *ctx)
{
	struct board_ctx *b = ctx;

	return b->rst ? reset_control_status(b->rst) : -ENODEV;
}

static u32 board_rd_mcu(void *ctx)
{
	struct board_ctx *b = ctx;

	return readl(b->mcu + 0x600);
}

static int board_mcu_set(void *ctx, bool asserted)
{
	struct board_ctx *b = ctx;

	if (!b->rst)
		return -ENODEV;
	return asserted ? reset_control_assert(b->rst) :
			  reset_control_deassert(b->rst);
}

static void board_poll_delay(void *ctx)
{
	(void)ctx;
	usleep_range(5000, 6000);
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

static int bound_name(struct platform_device *pdev, const char *name)
{
	int ok = 0;

	if (!pdev)
		return 0;
	device_lock(&pdev->dev);
	if (pdev->dev.driver && pdev->dev.driver->name &&
	    !strcmp(pdev->dev.driver->name, name))
		ok = 1;
	device_unlock(&pdev->dev);
	return ok;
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

static int board_v18_snapshot(void *ctx, struct conn397_sample *s)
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

static int board_v18_switch(void *ctx, bool on)
{
	(void)ctx;
	return miel_pwrap_vcn393_switch(on);
}

static void board_settle(void *ctx)
{
	(void)ctx;
	usleep_range(1000, 1200);
}

static void board_finish(struct board_ctx *b)
{
	if (b->rst) {
		reset_control_release(b->rst);
		reset_control_put(b->rst);
	}
	if (b->view_held)
		b->view.end(&b->view);
	if (b->mcu)
		iounmap(b->mcu);
	if (b->mcu_region)
		release_mem_region(0x18002000, SZ_4K);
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
	struct device_node *pg = NULL, *infra_np = NULL, *np = NULL;
	struct device_node *wdt = NULL, *mcu_np = NULL;
	struct platform_device *wifi = NULL;
	struct of_phandle_args ref;
	struct resource sr, ir, mr;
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
	mode = of_get_property(of_chosen, "xiaomi,miel-v21-wifi", &size);
	if (!mode || size != sizeof("manual") || memcmp(mode, "manual", size)) {
		conn_block(r, "mode");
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
	mcu_np = of_find_node_by_path("/consys@18002000");
	if (!mcu_np || of_address_to_resource(mcu_np, 0, &mr) ||
	    resource_type(&mr) != IORESOURCE_MEM ||
	    mr.start != 0x18002000 || resource_size(&mr) != SZ_4K) {
		conn_block(r, "mcu");
		goto fail;
	}
	wifi = of_find_device_by_node(np);
	if (!wifi) {
		conn_block(r, "reset");
		goto fail;
	}
	b->rst = reset_control_get_exclusive_released(&wifi->dev, "mcu");
	put_device(&wifi->dev);
	wifi = NULL;
	if (IS_ERR_OR_NULL(b->rst)) {
		b->rst = NULL;
		conn_block(r, "reset");
		goto fail;
	}
	ret = reset_control_acquire(b->rst);
	if (ret) {
		reset_control_put(b->rst);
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
	if (!request_mem_region(0x18002000, SZ_4K, "miel-conn397")) {
		conn_block(r, "mcu");
		goto fail;
	}
	b->mcu_region = true;
	b->mcu = ioremap(0x18002000, SZ_4K);
	if (!b->mcu) {
		conn_block(r, "map");
		goto fail;
	}
	ret = miel_infra_view_begin(&b->view);
	if (ret) {
		conn_block(r, "owner");
		goto fail;
	}
	b->view_held = true;
	of_node_put(mcu_np);
	of_node_put(wdt);
	of_node_put(np);
	of_node_put(infra_np);
	of_node_put(pg);
	return 0;
fail:
	of_node_put(mcu_np);
	of_node_put(wdt);
	of_node_put(np);
	of_node_put(infra_np);
	of_node_put(pg);
	board_finish(b);
	return -ENODEV;
}

static void capture397(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = &board, .prepare = board_prepare, .finish = board_finish_void,
		.rd_spm = board_rd_spm, .wr_spm = board_wr_spm,
		.rd_infra = board_rd_infra, .wr_infra = board_wr_infra,
		.delay = board_delay, .reset_status = board_reset_status,
		.bindings = board_bindings, .v18_snapshot = board_v18_snapshot,
		.v18_switch = board_v18_switch, .settle = board_settle,
		.rd_mcu = board_rd_mcu, .mcu_set = board_mcu_set,
		.poll_delay = board_poll_delay,
	};

	run_conn397(&hw, r);
}
#endif

static char sample[320] = "load=unavailable";

static const char *status_name(enum conn_status s)
{
	switch (s) {
	case CONN_OK:
		return "ok";
	case CONN_PROT_TIMEOUT:
		return "prot-timeout";
	case CONN_V18_ON_FAIL:
		return "v18-on-fail";
	case CONN_V18_VERIFY_FAIL:
		return "v18-verify-fail";
	case CONN_PULSE_TIMEOUT:
		return "pulse-timeout";
	case CONN_PWR_FAIL:
		return "pwr-fail";
	case CONN_ACT_FAIL:
		return "act-fail";
	case CONN_CLEAR_ON_TIMEOUT:
		return "clear-on-timeout";
	case CONN_REL_FAIL:
		return "rel-fail";
	case CONN_MCU_PRE_FAIL:
		return "mcu-pre-fail";
	case CONN_MCU_DEASSERT_FAIL:
		return "mcu-deassert-fail";
	case CONN_MCU_TIMEOUT:
		return "mcu-timeout";
	case CONN_MCU_FAULT:
		return "mcu-fault";
	case CONN_MCU_ASSERT_FAIL:
		return "mcu-assert-fail";
	case CONN_REPROTECT_TIMEOUT:
		return "reprotect-timeout";
	case CONN_RESTORE_TIMEOUT:
		return "restore-timeout";
	case CONN_V18_OFF_FAIL:
		return "v18-off-fail";
	case CONN_VERIFY_FAIL:
		return "verify-fail";
	case CONN_BLOCKED:
		return "blocked";
	default:
		return "unavailable";
	}
}

static void format397(char *buf, size_t len, const struct conn_result *r)
{
	if (r->status == CONN_UNAVAILABLE) {
		scnprintf(buf, len, "load=unavailable");
		return;
	}
	if (r->status == CONN_BLOCKED) {
		scnprintf(buf, len, "load=blocked:%s",
			  r->reason ? r->reason : "prepare");
		return;
	}
	scnprintf(buf, len,
		  "load=%s pre=%u%u:%02x bus=%05x:%05x mid=%05x:%05x "
		  "v18=%u%u%u:%u%u%u:%u%u%u pulse=%u%u "
		  "pwr=%u%u:%02x:%05x:%05x:%u%u%u "
		  "act=%u%u:%02x:%05x:%05x:%u%u%u "
		  "rel=%u%u:%02x:%05x:%05x:%u%u%u reprot=%05x:%05x "
		  "mcu=%08x:%08x:%02u:%d:%d "
		  "r=%u%u:%02x:%u%u%u post=%u%u:%02x bus=%05x:%05x rst=%d:%d",
		  status_name(r->status),
		  (r->pre_sta >> 1) & 1, (r->pre_sta2 >> 1) & 1,
		  r->pre_ctl & 0x1f, r->pre_prot, r->pre_ack,
		  r->mid_prot, r->mid_ack,
		  r->v18_pre >> 2 & 1, r->v18_pre >> 1 & 1, r->v18_pre & 1,
		  r->v18_on >> 2 & 1, r->v18_on >> 1 & 1, r->v18_on & 1,
		  r->v18_final >> 2 & 1, r->v18_final >> 1 & 1, r->v18_final & 1,
		  (r->pulse_sta >> 1) & 1, (r->pulse_sta2 >> 1) & 1,
		  (r->pwr_sta >> 1) & 1, (r->pwr_sta2 >> 1) & 1,
		  r->pwr_ctl & 0x1f, r->pwr_prot, r->pwr_ack,
		  r->v18_pwr >> 2 & 1, r->v18_pwr >> 1 & 1, r->v18_pwr & 1,
		  (r->act_sta >> 1) & 1, (r->act_sta2 >> 1) & 1,
		  r->act_ctl & 0x1f, r->act_prot, r->act_ack,
		  r->v18_act >> 2 & 1, r->v18_act >> 1 & 1, r->v18_act & 1,
		  (r->rel_sta >> 1) & 1, (r->rel_sta2 >> 1) & 1,
		  r->rel_ctl & 0x1f, r->rel_prot, r->rel_ack,
		  r->v18_rel >> 2 & 1, r->v18_rel >> 1 & 1, r->v18_rel & 1,
		  r->reprot_prot, r->reprot_ack,
		  r->mcu_pre, r->mcu_post, r->mcu_polls,
		  r->mcu_deassert_rst, r->mcu_assert_rst,
		  (r->rest_sta >> 1) & 1, (r->rest_sta2 >> 1) & 1,
		  r->rest_ctl & 0x1f,
		  r->v18_rest >> 2 & 1, r->v18_rest >> 1 & 1, r->v18_rest & 1,
		  (r->post_sta >> 1) & 1, (r->post_sta2 >> 1) & 1,
		  r->post_ctl & 0x1f, r->post_prot, r->post_ack,
		  r->pre_rst, r->post_rst);
}

static int show397(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops397 = { .get = show397 };
module_param_cb(state, &ops397, NULL, 0400);

static int __init conn397_init(void)
{
	struct conn_result result;

	capture397(&result);
	format397(sample, sizeof(sample), &result);
	return 0;
}

static void __exit conn397_exit(void) {}
module_init(conn397_init);
module_exit(conn397_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur isolated CONN power cycle with VCN18 held on");
