// SPDX-License-Identifier: GPL-2.0-only
/* Подготовка CONNSYS с записью ключа SPM, линиями VCN33/VCN28,
 * чтением A-die, EMI-патчами и сбросом MCU. */
#include <linux/module.h>
#include <linux/kernel.h>
#include <linux/types.h>
#include <linux/string.h>
#include <linux/of.h>

#define CONN405_PROT0 0x16000u
#define CONN405_PROT1 0x40000u
#define CONN405_OFF 0x12u
#define CONN405_SPIN 2000u
#define CONN405_PIN24_MASK 0x77777777u
#define CONN405_PIN24_VAL 0x11111111u
#define CONN405_PIN23_MASK 0x70000000u
#define CONN405_PIN23_VAL 0x10000000u
#define CONN405_IO_MASK 0x07ffffffu
#define CONN405_IO_VAL 0x00001209u
#define CONN405_CCU_OFF 0xc14u
#define CONN405_CHIP_VER 0x100b0000u
#define CONN405_RF_STATUS 0x00u
#define CONN405_RF_ADDR 0x50u
#define CONN405_RF_WDAT 0x54u
#define CONN405_RF_RDAT 0x58u
#define CONN405_ADIE_CTL 0x500u
#define CONN405_ADIE_RSV 0x130u
#define CONN405_ADIE_MASK 0x300u
#define CONN405_PRIMARY 0x6631u
#define CONN405_SECONDARY 0x6635u
#define CONN405_PRIMARY_ID 0x100u
#define CONN405_ID_BIT BIT(10)
#define CONN405_KEY_VAL 0x0b160001u
#define CONN405_KEY_MASK 0xffff0001u
#define CONN405_EMI_SIZE 0x400000u
/* Восемь чтений ключа с паузой 10 мкс: запись успевает дойти до SPM. */
#define CONN405_KEY_POLLS 8u
#define CONN405_KEY_NOPROBE 0xffffffffu
#define CONN405_KEY_PROBEERR 0xfffffffeu
/* На v403 PROJECT_CODE читается как ноль: подтверждаем только младшие 16 бит. */
#define CONN405_KEY_READ_MASK 0x0000ffffu

enum conn405_area {
	CONN405_SPM,
	CONN405_INFRA,
	CONN405_MCU,
	CONN405_MISC_OFF,
	CONN405_MISC_ON,
	CONN405_AFE,
	CONN405_RGU,
	CONN405_GPIO,
	CONN405_IOCFG,
	CONN405_RF,
	CONN405_AREAS,
};

enum conn_status {
	CONN_UNAVAILABLE,
	CONN_BLOCKED,
	CONN_OK,
	CONN_PROT_TIMEOUT,
	CONN_V18_ON_FAIL,
	CONN_V18_VERIFY_FAIL,
	CONN_V33_ON_FAIL,
	CONN_V33_VERIFY_FAIL,
	CONN_V28_ON_FAIL,
	CONN_V28_VERIFY_FAIL,
	CONN_RAIL_VERIFY_FAIL,
	CONN_PIN_FAIL,
	CONN_PULSE_TIMEOUT,
	CONN_PWR_FAIL,
	CONN_ACT_FAIL,
	CONN_CLEAR_ON_TIMEOUT,
	CONN_REL_FAIL,
	CONN_CCU_FAIL,
	CONN_CHIP_FAIL,
	CONN_CFG_FAIL,
	CONN_ADIE_FAIL,
	CONN_KEY_FAIL,
	CONN_FW_LOAD_FAIL,
	CONN_EMI_FAIL,
	CONN_RF_RESTORE_FAIL,
	CONN_MCU_PRE_FAIL,
	CONN_MCU_DEASSERT_FAIL,
	CONN_MCU_TIMEOUT,
	CONN_MCU_FAULT,
	CONN_MCU_ASSERT_FAIL,
	CONN_CFG_RESTORE_FAIL,
	CONN_CCU_RESTORE_FAIL,
	CONN_PIN_RESTORE_FAIL,
	CONN_KEY_RESTORE_FAIL,
	CONN_REPROTECT_TIMEOUT,
	CONN_RESTORE_TIMEOUT,
	CONN_V18_OFF_FAIL,
	CONN_V28_OFF_FAIL,
	CONN_V33_OFF_FAIL,
	CONN_VERIFY_FAIL,
};

struct conn405_sample {
	u8 req, en, stb;
	u8 v28, v33, vs2;
};

struct emi405_result {
	u8 mask;
	u32 mapping[4];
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
	u8 v33_pre, v33_on, v33_final;
	u8 v28_pre, v28_on, v28_final;
	u16 raw33[6], raw28[4];
	int pre_rst, post_rst;
	u32 key_pre, key_final, key_first, key_last, key_probe, ccu_pre;
	u8 key_polls;
	u32 pin24_pre, pin23_pre, io_pre;
	u8 aux28_pre, aux33_pre, vs2_pre;
	u32 chip_ver, chip_cfg, chip_hw, chip_fw;
	u16 cfg_mask;
	u16 adie;
	u8 rf_status;
	struct emi405_result emi;
	u8 wc;
};

struct conn_patch {
	enum conn405_area area;
	u16 off;
	u32 mask, val;
};

static const struct conn_patch conn405_patches[] = {
	{ CONN405_MISC_ON, 0x168, BIT(0), BIT(0) },
	{ CONN405_AFE, 0x030, U32_MAX, 0x40088 },
	{ CONN405_AFE, 0x104, U32_MAX, 0xa8808800 },
	{ CONN405_MCU, 0x504, U32_MAX, 0xf0170000 },
	{ CONN405_MCU, 0x508, U32_MAX, 0xf02a0000 },
	{ CONN405_MISC_ON, 0x240, BIT(7), 0 },
	/* co_clock_flag=1 в WMT_SOC.cfg: штатный XO control пишет 0x204 и 0x200. */
	{ CONN405_MISC_ON, 0x204, 0xff01, 0x600 },
	{ CONN405_MISC_ON, 0x200, 0xffff, 0x708 },
	{ CONN405_MCU, 0x440, U32_MAX, 0x90000002 },
	{ CONN405_RGU, 0x284, 0x000f0000, 0x00040000 },
};

struct conn_hw {
	void *ctx;
	int (*prepare)(void *ctx, struct conn_result *r);
	void (*finish)(void *ctx);
	int (*rd_reg)(void *ctx, enum conn405_area area, u16 off, u32 *value);
	int (*wr_reg)(void *ctx, enum conn405_area area, u16 off, u32 value);
	void (*delay)(void *ctx);
	int (*reset_status)(void *ctx);
	int (*bindings)(void *ctx);
	int (*v18_snapshot)(void *ctx, struct conn405_sample *s);
	int (*v18_switch)(void *ctx, bool on);
	int (*v33_switch)(void *ctx, bool on);
	int (*v28_switch)(void *ctx, bool on);
	int (*rails_profile)(void *ctx, u16 *w33, u16 *w28);
	int (*patch_emi)(void *ctx, u16 adie, struct emi405_result *result);
	void (*settle)(void *ctx);
	int (*mcu_set)(void *ctx, bool asserted);
	void (*poll_delay)(void *ctx);
	void (*chip_delay)(void *ctx);
	void (*spi_delay)(void *ctx);
};

static void conn_block(struct conn_result *r, const char *reason)
{
	r->status = CONN_BLOCKED;
	r->reason = reason;
}

static u32 masked_bus(u32 bank0, u32 bank1)
{
	return (bank0 & CONN405_PROT0) | (bank1 & CONN405_PROT1);
}

static u8 sample_bits(const struct conn405_sample *s)
{
	return (s->req ? 4 : 0) | (s->en ? 2 : 0) | (s->stb ? 1 : 0);
}

static bool rails_on(const struct conn405_sample *s)
{
	return sample_bits(s) == 7 && (s->v33 & 15) == 7 &&
	       (s->v28 & 7) == 7;
}

static int apply_mask(struct conn_hw *h, enum conn405_area area, u16 off,
		      u32 mask, u32 want)
{
	u32 cur;
	int ret;

	ret = h->rd_reg(h->ctx, area, off, &cur);
	if (ret)
		return -EIO;
	if ((cur & mask) == want)
		return 0;
	ret = h->wr_reg(h->ctx, area, off, (cur & ~mask) | want);
	if (ret)
		return -EIO;
	ret = h->rd_reg(h->ctx, area, off, &cur);
	if (ret)
		return -EIO;
	return (cur & mask) == want ? 0 : -EIO;
}

static int restore_mask(struct conn_hw *h, enum conn405_area area, u16 off,
			u32 mask, u32 old)
{
	u32 cur;
	int ret;

	ret = h->rd_reg(h->ctx, area, off, &cur);
	if (ret)
		return -EIO;
	ret = h->wr_reg(h->ctx, area, off, (cur & ~mask) | old);
	if (ret)
		return -EIO;
	ret = h->rd_reg(h->ctx, area, off, &cur);
	if (ret)
		return -EIO;
	return (cur & mask) == old ? 0 : -EIO;
}

static int check_mask(struct conn_hw *h, enum conn405_area area, u16 off,
		      u32 mask, u32 want)
{
	u32 cur;

	if (h->rd_reg(h->ctx, area, off, &cur))
		return -EIO;
	return (cur & mask) == want ? 0 : -EIO;
}

static int chip_ident(struct conn_hw *h, struct conn_result *r)
{
	u32 v;
	int i, ret;

	for (i = 0; i < 10; i++) {
		ret = h->rd_reg(h->ctx, CONN405_MISC_OFF, 0x10, &v);
		if (ret)
			return -EIO;
		r->chip_ver = v;
		if (v == CONN405_CHIP_VER)
			break;
		if (i + 1 < 10)
			h->chip_delay(h->ctx);
	}
	ret = h->rd_reg(h->ctx, CONN405_MISC_OFF, 0x1c, &v);
	if (ret)
		return -EIO;
	r->chip_cfg = v & 0xf;
	ret = h->rd_reg(h->ctx, CONN405_MCU, 0x00, &v);
	if (ret)
		return -EIO;
	r->chip_hw = v & 0xffff;
	ret = h->rd_reg(h->ctx, CONN405_MCU, 0x04, &v);
	if (ret)
		return -EIO;
	r->chip_fw = v & 0xffff;
	if (r->chip_ver != CONN405_CHIP_VER || r->chip_cfg != 2 ||
	    r->chip_hw != 0x8a00 || r->chip_fw != 0x8a00)
		return -ENODEV;
	return 0;
}

static int adie_read_once(struct conn_hw *h, u32 cmd, u32 *id, u8 *rf_obs)
{
	u32 v;
	int i;
	bool activity = false;

	for (i = 0; i < 10; i++) {
		if (h->rd_reg(h->ctx, CONN405_RF, CONN405_RF_STATUS, &v))
			return -EIO;
		*rf_obs |= (u8)v;
		if (!(v & (BIT(0) | BIT(5))))
			break;
		if (i + 1 < 10)
			h->spi_delay(h->ctx);
	}
	if (i == 10)
		return -ETIMEDOUT;
	if (h->wr_reg(h->ctx, CONN405_RF, CONN405_RF_ADDR, cmd))
		return -EIO;
	for (i = 0; i < 10; i++) {
		if (h->rd_reg(h->ctx, CONN405_RF, CONN405_RF_STATUS, &v))
			return -EIO;
		*rf_obs |= (u8)v;
		if (!(v & BIT(0)))
			break;
		if (i + 1 < 10)
			h->spi_delay(h->ctx);
	}
	if (i == 10)
		return -ETIMEDOUT;
	if (h->wr_reg(h->ctx, CONN405_RF, CONN405_RF_WDAT, 0))
		return -EIO;
	for (i = 0; i < 10; i++) {
		if (h->rd_reg(h->ctx, CONN405_RF, CONN405_RF_STATUS, &v))
			return -EIO;
		*rf_obs |= (u8)v;
		if (v & BIT(5))
			activity = true;
		if (!(v & (BIT(0) | BIT(5))))
			break;
		if (i + 1 < 10)
			h->spi_delay(h->ctx);
	}
	if (!activity)
		return -ENODATA;
	if (i == 10)
		return -ETIMEDOUT;
	if (h->rd_reg(h->ctx, CONN405_RF, CONN405_RF_RDAT, &v))
		return -EIO;
	*id = v >> 16;
	return 0;
}

static int adie_detect(struct conn_hw *h, struct conn_result *r)
{
	static const struct {
		u32 cmd;
		u16 expect;
	} cand[] = {
		{ 0xb024u, CONN405_PRIMARY },
		{ 0xb02cu, CONN405_SECONDARY },
	};
	u32 v;
	int i, ret;
	bool opened = false;

	if (h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL, &v))
		return -EIO;
	if (v & BIT(0))
		return -EBUSY;
	if (h->wr_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL,
		      v | BIT(0)))
		return -EIO;
	opened = true;
	if (h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL, &v) ||
	    !(v & BIT(0))) {
		ret = -EIO;
		goto close;
	}
	ret = -ENODEV;
	for (i = 0; i < ARRAY_SIZE(cand); i++) {
		u32 id1 = 0, id2 = 0;

		ret = adie_read_once(h, cand[i].cmd, &id1, &r->rf_status);
		if (ret)
			goto close;
		ret = adie_read_once(h, cand[i].cmd, &id2, &r->rf_status);
		if (ret) {
			r->adie = (u16)id1;
			goto close;
		}
		r->adie = (u16)id2;
		if (id1 != id2) {
			ret = -EIO;
			goto close;
		}
		if (id2 == cand[i].expect) {
			r->adie = (u16)id2;
			ret = 0;
			goto close;
		}
		ret = -ENODEV;
	}
close:
	if (!opened)
		return ret;
	if (h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL, &v))
		return -EUCLEAN;
	if (h->wr_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL,
		      v & ~BIT(0)))
		return -EUCLEAN;
	if (h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_CTL, &v) ||
	    (v & BIT(0)))
		return -EUCLEAN;
	return ret;
}

static void run_conn405(struct conn_hw *h, struct conn_result *r)
{
	struct conn405_sample s;
	unsigned int i, j;
	bool prot_written = false, prot_ok = false, v18_on = false;
	bool v33_on = false, v28_on = false;
	bool started = false, second_written = false, restored = false;
	bool cleared = false, active_cleared = false;
	bool v18_final_read = false, v33_final_read = false, v28_final_read = false;
	bool pin24_changed = false, pin23_changed = false, io_changed = false;
	bool pin_touched = false, ccu_changed = false;
	bool ccu_touched = false;
	bool cfg_restore_failed = false, ccu_restore_failed = false;
	bool pin_restore_failed = false;
	bool id_checked = false, id_changed = false, id_touched = false;
	bool v18_off_failed = false, v33_off_failed = false, v28_off_failed = false;
	bool key_written = false, key_restore_failed = false;
	bool verify_failed = false;
	bool cleanup_complete = false;
	u32 saved_patch[ARRAY_SIZE(conn405_patches)] = {};
	bool patch_changed[ARRAY_SIZE(conn405_patches)] = {};
	u32 ccu_saved, id_saved = 0;
	u32 pin24_saved, pin23_saved, io_saved;
	u32 pin23_cur, io_cur;
	u32 p0, p1, a0, a1, key_now, ccu_now, cur;
	u32 ctl, act, back, cg, post_cg, key_new;
	int rst, ret;
	enum conn_status status = CONN_UNAVAILABLE;

	memset(r, 0, sizeof(*r));
	r->status = CONN_UNAVAILABLE;
	r->mcu_deassert_rst = -1;
	r->mcu_assert_rst = -1;
	r->key_probe = CONN405_KEY_NOPROBE;
	if (!h || !h->prepare || !h->rd_reg || !h->wr_reg ||
	    !h->v18_snapshot || !h->v18_switch || !h->v33_switch ||
	    !h->v28_switch || !h->rails_profile || !h->patch_emi ||
	    !h->mcu_set || !h->poll_delay || !h->chip_delay ||
	    !h->spi_delay)
		return;
	if (h->prepare(h->ctx, r))
		return;

	if (h->rd_reg(h->ctx, CONN405_SPM, 0x000, &key_now) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->pre_sta) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &r->pre_sta2) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &r->pre_ctl)) {
		conn_block(r, "spm");
		goto out;
	}
	r->key_pre = key_now;

	if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c8, &cg) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c14, &ccu_now)) {
		conn_block(r, "infra");
		goto out;
	}
	r->pre_prot = masked_bus(p0, p1);
	r->pre_ack = masked_bus(a0, a1);
	r->ccu_pre = ccu_now;
	ccu_saved = ccu_now;

	if (h->rd_reg(h->ctx, CONN405_GPIO, 0x480, &cur) ||
	    h->rd_reg(h->ctx, CONN405_GPIO, 0x470, &pin23_cur) ||
	    h->rd_reg(h->ctx, CONN405_IOCFG, 0xc00, &io_cur)) {
		conn_block(r, "pin");
		goto out;
	}
	r->pin24_pre = cur & CONN405_PIN24_MASK;
	r->pin23_pre = pin23_cur & CONN405_PIN23_MASK;
	r->io_pre = io_cur & CONN405_IO_MASK;
	pin24_saved = r->pin24_pre;
	pin23_saved = r->pin23_pre;
	io_saved = r->io_pre;

	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!(r->key_pre & BIT(0))) {
		conn_block(r, "key");
		goto out;
	}
	if ((r->pre_sta & BIT(1)) || (r->pre_sta2 & BIT(1))) {
		conn_block(r, "power");
		goto out;
	}
	if ((r->pre_ctl & 0x1f) != CONN405_OFF) {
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
	r->v33_pre = s.v33 & 15;
	r->v28_pre = s.v28 & 7;
	r->aux28_pre = s.v28 & 7;
	r->aux33_pre = s.v33 & 15;
	r->vs2_pre = s.vs2 & 0x7f;
	if (r->v18_pre) {
		conn_block(r, "v18");
		goto out;
	}
	if (r->aux28_pre || r->aux33_pre) {
		conn_block(r, "rails");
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
	(void)h->rails_profile(h->ctx, r->raw33, r->raw28);

	/* Защита шин ставится при выключенном домене. */
	prot_written = true;
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a0, CONN405_PROT0);
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a8, CONN405_PROT1);
	for (i = 0; i < CONN405_SPIN; i++) {
		if (h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
		    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1))
			break;
		if ((a0 & CONN405_PROT0) == CONN405_PROT0 &&
		    (a1 & CONN405_PROT1) == CONN405_PROT1) {
			prot_ok = true;
			break;
		}
		if (i + 1 < CONN405_SPIN)
			h->delay(h->ctx);
	}
	if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1)) {
		status = CONN_PROT_TIMEOUT;
		goto clear_prot;
	}
	r->mid_prot = masked_bus(p0, p1);
	r->mid_ack = masked_bus(a0, a1);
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
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &p0) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &p1) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &cur) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    (p0 & BIT(1)) || (p1 & BIT(1)) ||
	    (cur & 0x1f) != CONN405_OFF ||
	    masked_bus(a0, a1) != 0x56000) {
		status = CONN_V18_VERIFY_FAIL;
		goto clear_prot;
	}

	/* Линии PRIMARY_ADIE 0x6631: сначала VCN33, затем VCN28. */
	ret = h->v33_switch(h->ctx, true);
	if (ret) {
		status = CONN_V33_ON_FAIL;
		goto clear_prot;
	}
	v33_on = true;
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || sample_bits(&s) != 7 ||
	    (s.v33 & 15) != 7) {
		status = CONN_V33_VERIFY_FAIL;
		goto clear_prot;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || sample_bits(&s) != 7 ||
	    (s.v33 & 15) != 7) {
		status = CONN_V33_VERIFY_FAIL;
		goto clear_prot;
	}
	r->v33_on = s.v33 & 15;

	ret = h->v28_switch(h->ctx, true);
	if (ret) {
		status = CONN_V28_ON_FAIL;
		goto clear_prot;
	}
	v28_on = true;
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || !rails_on(&s)) {
		status = CONN_V28_VERIFY_FAIL;
		goto clear_prot;
	}
	if (h->settle)
		h->settle(h->ctx);
	if (h->v18_snapshot(h->ctx, &s) || !rails_on(&s)) {
		status = CONN_V28_VERIFY_FAIL;
		goto clear_prot;
	}
	r->v28_on = s.v28 & 7;

	/* Штатный pinmux D-die/A-die до включения домена. */
	pin24_changed = r->pin24_pre != CONN405_PIN24_VAL;
	pin23_changed = r->pin23_pre != CONN405_PIN23_VAL;
	io_changed = r->io_pre != CONN405_IO_VAL;
	pin_touched = pin24_changed || pin23_changed || io_changed;
	if ((pin24_changed &&
	     apply_mask(h, CONN405_GPIO, 0x480, CONN405_PIN24_MASK,
			CONN405_PIN24_VAL)) ||
	    (pin23_changed &&
	     apply_mask(h, CONN405_GPIO, 0x470, CONN405_PIN23_MASK,
			CONN405_PIN23_VAL)) ||
	    (io_changed &&
	     apply_mask(h, CONN405_IOCFG, 0xc00, CONN405_IO_MASK,
			CONN405_IO_VAL))) {
		status = CONN_PIN_FAIL;
		goto cleanup_domain_off;
	}
	for (i = 0; i < 15; i++)
		h->delay(h->ctx);

	/* Глобальный ключ SPM с PROJECT_CODE перед подъёмом домена. */
	key_new = (r->key_pre & ~CONN405_KEY_MASK) | CONN405_KEY_VAL;
	if (key_new != r->key_pre) {
		key_written = true;
		if (h->wr_reg(h->ctx, CONN405_SPM, 0x000, key_new)) {
			status = CONN_KEY_FAIL;
			goto cleanup_domain_off;
		}
		for (i = 0; i < CONN405_KEY_POLLS; i++) {
			if (i)
				h->delay(h->ctx);
			if (h->rd_reg(h->ctx, CONN405_SPM, 0x000, &cur)) {
				status = CONN_KEY_FAIL;
				goto cleanup_domain_off;
			}
			if (!i)
				r->key_first = cur;
			r->key_last = cur;
			r->key_polls = i + 1;
			if (cur == key_new ||
			    cur == (key_new & CONN405_KEY_READ_MASK))
				break;
		}
		if (r->key_last != key_new &&
		    r->key_last != (key_new & CONN405_KEY_READ_MASK)) {
			u32 probe = key_new & ~1u;

			/* Проба бита 0 отличает защиту записи от нечитаемых
			 * битов PROJECT_CODE; затем снова пишем рабочее значение.
			 */
			if (h->wr_reg(h->ctx, CONN405_SPM, 0x000, probe) ||
			    h->rd_reg(h->ctx, CONN405_SPM, 0x000,
				      &r->key_probe))
				r->key_probe = CONN405_KEY_PROBEERR;
			(void)h->wr_reg(h->ctx, CONN405_SPM, 0x000, key_new);
			status = CONN_KEY_FAIL;
			goto cleanup_domain_off;
		}
	}

	/* Изолированный подъём питания: PWR_ON, затем PWR_ON_2ND. */
	ctl = r->pre_ctl;
	r->pulse_sta = r->pre_sta;
	r->pulse_sta2 = r->pre_sta2;
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, ctl | BIT(2));
	started = true;
	for (i = 0; i < CONN405_SPIN; i++) {
		if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->pulse_sta))
			break;
		if (r->pulse_sta & BIT(1))
			break;
		if (i + 1 < CONN405_SPIN)
			h->delay(h->ctx);
	}
	if (r->pulse_sta & BIT(1)) {
		(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304,
				ctl | BIT(2) | BIT(3));
		second_written = true;
		for (i = 0; i < CONN405_SPIN; i++) {
			if (h->rd_reg(h->ctx, CONN405_SPM, 0x170,
				      &r->pulse_sta2))
				break;
			if (r->pulse_sta2 & BIT(1))
				break;
			if (i + 1 < CONN405_SPIN)
				h->delay(h->ctx);
		}
	} else {
		r->pulse_sta2 = 0;
	}
	if (!(r->pulse_sta & BIT(1)) || !(r->pulse_sta2 & BIT(1))) {
		status = CONN_PULSE_TIMEOUT;
		goto restore_power;
	}

	if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->pwr_sta) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &r->pwr_sta2) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &r->pwr_ctl) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c8, &cg) ||
	    h->v18_snapshot(h->ctx, &s)) {
		status = CONN_PWR_FAIL;
		goto restore_power;
	}
	r->pwr_prot = masked_bus(p0, p1);
	r->pwr_ack = masked_bus(a0, a1);
	r->v18_pwr = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!(r->pwr_sta & BIT(1)) || !(r->pwr_sta2 & BIT(1)) ||
	    (r->pwr_ctl & 0x1f) != 0x1e || r->pwr_prot != 0x56000 ||
	    r->pwr_ack != 0x56000 || r->v18_pwr != 7 || rst != 1 ||
	    (cg & BIT(24))) {
		status = CONN_PWR_FAIL;
		goto restore_power;
	}

	/* Снятие CLK_DIS, изоляции и сброса домена под полной защитой. */
	act = ctl | BIT(2) | BIT(3);
	act &= ~BIT(4);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, act);
	act &= ~BIT(1);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, act);
	act |= BIT(0);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, act);
	for (i = 0; i < 500; i++)
		h->delay(h->ctx);

	if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->act_sta) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &r->act_sta2) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &r->act_ctl) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c8, &cg) ||
	    h->v18_snapshot(h->ctx, &s)) {
		status = CONN_ACT_FAIL;
		goto restore_act;
	}
	r->act_prot = masked_bus(p0, p1);
	r->act_ack = masked_bus(a0, a1);
	r->v18_act = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!(r->act_sta & BIT(1)) || !(r->act_sta2 & BIT(1)) ||
	    (r->act_ctl & 0x1f) != 0x0d || r->act_prot != 0x56000 ||
	    r->act_ack != 0x56000 || r->v18_act != 7 || rst != 1 ||
	    (cg & BIT(24))) {
		status = CONN_ACT_FAIL;
		goto restore_act;
	}
	status = CONN_OK;

	/* Снимаем защиту шин на подтверждённом активном домене. */
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a4, CONN405_PROT0);
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2ac, CONN405_PROT1);
	for (i = 0; i < CONN405_SPIN; i++) {
		if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
		    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1))
			break;
		if (!(p0 & CONN405_PROT0) && !(p1 & CONN405_PROT1)) {
			active_cleared = true;
			break;
		}
		if (i + 1 < CONN405_SPIN)
			h->delay(h->ctx);
	}
	for (j = 0; j < 10; j++)
		h->delay(h->ctx);
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->rel_sta) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &r->rel_sta2) ||
	    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &r->rel_ctl) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c8, &cg) ||
	    h->v18_snapshot(h->ctx, &s)) {
		if (!active_cleared)
			status = CONN_CLEAR_ON_TIMEOUT;
		else
			status = CONN_REL_FAIL;
		goto restore_cfg;
	}
	r->rel_prot = masked_bus(p0, p1);
	r->rel_ack = masked_bus(a0, a1);
	r->v18_rel = sample_bits(&s);
	rst = h->reset_status ? h->reset_status(h->ctx) : -EIO;
	if (!active_cleared)
		status = CONN_CLEAR_ON_TIMEOUT;
	else if (!(r->rel_sta & BIT(1)) || !(r->rel_sta2 & BIT(1)) ||
		 (r->rel_ctl & 0x1f) != 0x0d || r->rel_prot ||
		 r->rel_ack != 0 || r->v18_rel != 7 || rst != 1 ||
		 (cg & BIT(24)))
		status = CONN_REL_FAIL;

	/* Подготовка CONNSYS по штатному порядку при активном домене. */
	if (status == CONN_OK && active_cleared) {
		u32 a, b, p;
		int rc, st;

		if (h->v18_snapshot(h->ctx, &s) || !rails_on(&s)) {
			status = CONN_RAIL_VERIFY_FAIL;
			goto restore_cfg;
		}
		ccu_changed = r->ccu_pre != 0;
		ccu_touched = ccu_changed;
		if (ccu_changed &&
		    (h->wr_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF, 0) ||
		     h->rd_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF,
			       &cur) || cur != 0)) {
			status = CONN_CCU_FAIL;
			goto restore_cfg;
		}
		if (chip_ident(h, r)) {
			status = CONN_CHIP_FAIL;
			goto restore_cfg;
		}
		for (i = 0; i < ARRAY_SIZE(conn405_patches); i++) {
			const struct conn_patch *pch = &conn405_patches[i];

			if (h->rd_reg(h->ctx, pch->area, pch->off, &cur)) {
				status = CONN_CFG_FAIL;
				goto restore_cfg;
			}
			saved_patch[i] = cur & pch->mask;
			patch_changed[i] = saved_patch[i] != pch->val;
			if (!patch_changed[i]) {
				r->cfg_mask |= BIT(i);
				continue;
			}
			if (h->wr_reg(h->ctx, pch->area, pch->off,
				      (cur & ~pch->mask) | pch->val) ||
			    h->rd_reg(h->ctx, pch->area, pch->off, &cur) ||
			    (cur & pch->mask) != pch->val) {
				status = CONN_CFG_FAIL;
				goto restore_cfg;
			}
			r->cfg_mask |= BIT(i);
		}
		ret = adie_detect(h, r);
		if (ret == -EUCLEAN) {
			status = CONN_RF_RESTORE_FAIL;
			goto final_read;
		}
		if (ret) {
			status = CONN_ADIE_FAIL;
			goto restore_cfg;
		}
		ret = h->patch_emi(h->ctx, r->adie, &r->emi);
		if (ret) {
			status = (ret == -ENOENT || ret == -ENODEV ||
				  ret == -EINVAL || ret == -EBADMSG) ?
				 CONN_FW_LOAD_FAIL : CONN_EMI_FAIL;
			goto restore_cfg;
		}
		r->wc = 0;
		if (h->rd_reg(h->ctx, CONN405_MISC_ON,
			      CONN405_ADIE_RSV, &cur)) {
			status = CONN_CFG_FAIL;
			goto restore_cfg;
		}
		id_saved = cur & CONN405_ADIE_MASK;
		id_checked = true;
		id_changed = id_saved !=
			     (r->adie == CONN405_PRIMARY ?
			      CONN405_PRIMARY_ID : 0);
		id_touched = id_changed;
		if (id_changed) {
			u32 want = r->adie == CONN405_PRIMARY ?
				   CONN405_PRIMARY_ID : 0;

			if (h->wr_reg(h->ctx, CONN405_MISC_ON,
				      CONN405_ADIE_RSV,
				      (cur & ~CONN405_ADIE_MASK) | want) ||
			    h->rd_reg(h->ctx, CONN405_MISC_ON,
				      CONN405_ADIE_RSV, &cur) ||
			    (cur & CONN405_ADIE_MASK) != want) {
				status = CONN_CFG_FAIL;
				goto restore_cfg;
			}
		}
		r->cfg_mask |= CONN405_ID_BIT;

		if (h->v18_snapshot(h->ctx, &s) || !rails_on(&s)) {
			status = CONN_RAIL_VERIFY_FAIL;
			goto restore_cfg;
		}
		if (h->rd_reg(h->ctx, CONN405_MCU, 0x600, &a) ||
		    h->rd_reg(h->ctx, CONN405_MCU, 0x600, &b)) {
			status = CONN_MCU_PRE_FAIL;
			goto restore_cfg;
		}
		r->mcu_pre = a;
		if (a != b || a == U32_MAX || a == 0xdeadfeed ||
		    h->reset_status(h->ctx) != 1) {
			status = CONN_MCU_PRE_FAIL;
			goto restore_cfg;
		}
		rc = h->mcu_set(h->ctx, false);
		st = h->reset_status(h->ctx);
		r->mcu_deassert_rst = st > 0 ? 1 : st < 0 ? -1 : 0;
		if (rc || st != 0) {
			status = CONN_MCU_DEASSERT_FAIL;
			rc = h->mcu_set(h->ctx, true);
			st = h->reset_status(h->ctx);
			r->mcu_assert_rst =
				st > 0 ? 1 : st < 0 ? -1 : 0;
			if (rc || st != 1) {
				status = CONN_MCU_ASSERT_FAIL;
				goto final_read;
			}
			goto restore_cfg;
		}
		for (i = 0; i < 42; i++) {
			if (h->rd_reg(h->ctx, CONN405_MCU, 0x600, &p))
				p = U32_MAX;
			r->mcu_post = p;
			r->mcu_polls = i + 1;
			if (p == 0x1d1e)
				break;
			if (p == U32_MAX || p == 0xdeadfeed) {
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
		if (h->reset_status(h->ctx) != 0 && status == CONN_OK)
			status = CONN_MCU_DEASSERT_FAIL;
		rc = h->mcu_set(h->ctx, true);
		st = h->reset_status(h->ctx);
		r->mcu_assert_rst = st > 0 ? 1 : st < 0 ? -1 : 0;
		if (rc || st != 1) {
			status = CONN_MCU_ASSERT_FAIL;
			goto final_read;
		}
	}

restore_cfg:
	if (id_touched &&
	    (h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_RSV, &cur) ||
	     h->wr_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_RSV,
		       (cur & ~CONN405_ADIE_MASK) | id_saved) ||
	     h->rd_reg(h->ctx, CONN405_MISC_ON, CONN405_ADIE_RSV, &cur) ||
	     (cur & CONN405_ADIE_MASK) != id_saved))
		cfg_restore_failed = true;
	for (i = ARRAY_SIZE(conn405_patches); i-- > 0;) {
		const struct conn_patch *pch = &conn405_patches[i];

		if (!patch_changed[i])
			continue;
		if (h->rd_reg(h->ctx, pch->area, pch->off, &cur) ||
		    h->wr_reg(h->ctx, pch->area, pch->off,
			      (cur & ~pch->mask) | saved_patch[i]) ||
		    h->rd_reg(h->ctx, pch->area, pch->off, &cur) ||
		    (cur & pch->mask) != saved_patch[i])
			cfg_restore_failed = true;
	}
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a0, CONN405_PROT0);
	(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a8, CONN405_PROT1);
	for (i = 0; i < CONN405_SPIN; i++) {
		if (h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
		    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1))
			break;
		if ((a0 & CONN405_PROT0) == CONN405_PROT0 &&
		    (a1 & CONN405_PROT1) == CONN405_PROT1)
			break;
		if (i + 1 < CONN405_SPIN)
			h->delay(h->ctx);
	}
	if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1)) {
		r->reprot_prot = 0;
		r->reprot_ack = 0;
	} else {
		r->reprot_prot = masked_bus(p0, p1);
		r->reprot_ack = masked_bus(a0, a1);
	}
	if ((r->reprot_prot != 0x56000 || r->reprot_ack != 0x56000) &&
	    status == CONN_OK)
		status = CONN_REPROTECT_TIMEOUT;
	goto restore_act;

restore_act:
	back = ctl | BIT(2) | BIT(3);
	back &= ~BIT(4);
	back &= ~BIT(1);
	back |= BIT(0);
	back |= BIT(1);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, back);
	back &= ~BIT(0);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, back);
	back |= BIT(4);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, back);
	h->delay(h->ctx);
	back &= ~BIT(2);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, back);
	back &= ~BIT(3);
	(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, back);
	second_written = false;
	goto wait_restore;

restore_power:
	if (second_written)
		(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, ctl | BIT(3));
	if (started)
		(void)h->wr_reg(h->ctx, CONN405_SPM, 0x304, ctl);
	second_written = false;

wait_restore:
	for (i = 0; i < CONN405_SPIN; i++) {
		if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &r->rest_sta) ||
		    h->rd_reg(h->ctx, CONN405_SPM, 0x170, &r->rest_sta2) ||
		    h->rd_reg(h->ctx, CONN405_SPM, 0x304, &r->rest_ctl))
			break;
		if (!(r->rest_sta & BIT(1)) &&
		    !(r->rest_sta2 & BIT(1)) &&
		    (r->rest_ctl & 0x1f) == (ctl & 0x1f)) {
			restored = true;
			break;
		}
		if (i + 1 < CONN405_SPIN)
			h->delay(h->ctx);
	}
	if (!restored) {
		status = CONN_RESTORE_TIMEOUT;
		goto final_read;
	}
	if (h->v18_snapshot(h->ctx, &s)) {
		if (status == CONN_OK)
			status = CONN_V18_VERIFY_FAIL;
		goto cleanup_domain_off;
	}
	r->v18_rest = sample_bits(&s);
	if (r->v18_rest != 7 && status == CONN_OK)
		status = CONN_V18_VERIFY_FAIL;
	goto cleanup_domain_off;

cleanup_domain_off:
	if (key_written) {
		if (h->wr_reg(h->ctx, CONN405_SPM, 0x000, r->key_pre) ||
		    h->rd_reg(h->ctx, CONN405_SPM, 0x000, &cur) ||
		    cur != r->key_pre)
			key_restore_failed = true;
		key_written = false;
	}
	if (ccu_touched) {
		if (h->rd_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF, &cur) ||
		    h->wr_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF,
			      ccu_saved) ||
		    h->rd_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF,
			      &cur) || cur != ccu_saved)
			ccu_restore_failed = true;
	}
	if (io_changed &&
	    restore_mask(h, CONN405_IOCFG, 0xc00, CONN405_IO_MASK, io_saved))
		pin_restore_failed = true;
	if (pin23_changed &&
	    restore_mask(h, CONN405_GPIO, 0x470, CONN405_PIN23_MASK,
			 pin23_saved))
		pin_restore_failed = true;
	if (pin24_changed &&
	    restore_mask(h, CONN405_GPIO, 0x480, CONN405_PIN24_MASK,
			 pin24_saved))
		pin_restore_failed = true;
	goto clear_prot;

clear_prot:
	if (prot_written) {
		(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2a4, CONN405_PROT0);
		(void)h->wr_reg(h->ctx, CONN405_INFRA, 0x2ac, CONN405_PROT1);
		for (i = 0; i < CONN405_SPIN; i++) {
			if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
			    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1))
				break;
			if (!(p0 & CONN405_PROT0) &&
			    !(p1 & CONN405_PROT1)) {
				cleared = true;
				break;
			}
			if (i + 1 < CONN405_SPIN)
				h->delay(h->ctx);
		}
		if (!cleared)
			verify_failed = true;
	}
	/* Обратный порядок PRIMARY_ADIE: VCN28, VCN33, затем VCN18. */
	if (v28_on) {
		if (h->settle)
			h->settle(h->ctx);
		ret = h->v28_switch(h->ctx, false);
		if (ret) {
			v28_off_failed = true;
		} else {
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s)) {
				v28_off_failed = true;
			} else {
				r->v28_final = s.v28 & 7;
				v28_final_read = true;
				if (r->v28_final != 0)
					v28_off_failed = true;
			}
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s) ||
			    (s.v28 & 7) != 0) {
				v28_off_failed = true;
			} else {
				r->v28_final = 0;
				v28_final_read = true;
			}
		}
	}
	if (v33_on && !v28_off_failed) {
		if (h->settle)
			h->settle(h->ctx);
		ret = h->v33_switch(h->ctx, false);
		if (ret) {
			v33_off_failed = true;
		} else {
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s)) {
				v33_off_failed = true;
			} else {
				r->v33_final = s.v33 & 15;
				v33_final_read = true;
				if (r->v33_final != 0)
					v33_off_failed = true;
			}
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s) ||
			    (s.v33 & 15) != 0) {
				v33_off_failed = true;
			} else {
				r->v33_final = 0;
				v33_final_read = true;
			}
		}
	}
	/* Без подтверждённого выключения дочерних линий VCN18 не гасим. */
	if (v18_on && !v28_off_failed && !v33_off_failed) {
		if (h->settle)
			h->settle(h->ctx);
		ret = h->v18_switch(h->ctx, false);
		if (ret) {
			v18_off_failed = true;
		} else {
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s)) {
				v18_off_failed = true;
			} else {
				r->v18_final = sample_bits(&s);
				v18_final_read = true;
				if (r->v18_final != 0)
					v18_off_failed = true;
			}
			if (h->settle)
				h->settle(h->ctx);
			if (h->v18_snapshot(h->ctx, &s) ||
			    sample_bits(&s) != 0) {
				v18_off_failed = true;
			} else {
				r->v18_final = 0;
				v18_final_read = true;
			}
		}
	}
	cleanup_complete = true;
	goto final_read;

final_read:
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x16c, &p0)) {
		r->post_sta = 0;
		verify_failed = true;
	} else {
		r->post_sta = p0;
	}
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x170, &p1)) {
		r->post_sta2 = 0;
		verify_failed = true;
	} else {
		r->post_sta2 = p1;
	}
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x304, &cur)) {
		r->post_ctl = 0;
		verify_failed = true;
	} else {
		r->post_ctl = cur;
	}
	if (h->rd_reg(h->ctx, CONN405_INFRA, 0x220, &p0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x250, &p1)) {
		r->post_prot = 0;
		verify_failed = true;
	} else {
		r->post_prot = masked_bus(p0, p1);
	}
	if (h->rd_reg(h->ctx, CONN405_INFRA, 0x228, &a0) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x258, &a1) ||
	    h->rd_reg(h->ctx, CONN405_INFRA, 0x0c8, &post_cg)) {
		r->post_ack = 0;
		verify_failed = true;
	} else {
		r->post_ack = masked_bus(a0, a1);
	}
	r->post_rst = h->reset_status ?
		(h->reset_status(h->ctx) > 0 ? 1 : 0) : -1;
	if (h->rd_reg(h->ctx, CONN405_SPM, 0x000, &r->key_final))
		verify_failed = true;
	(void)h->rails_profile(h->ctx, r->raw33, r->raw28);
	if (!v18_final_read || !v28_final_read || !v33_final_read) {
		if (h->v18_snapshot(h->ctx, &s)) {
			if (cleanup_complete)
				v18_off_failed = true;
		} else {
			if (!v18_final_read)
				r->v18_final = sample_bits(&s);
			if (!v28_final_read)
				r->v28_final = s.v28 & 7;
			if (!v33_final_read)
				r->v33_final = s.v33 & 15;
		}
	}
	if (cleanup_complete) {
		if (r->key_final != r->key_pre)
			key_restore_failed = true;
		if ((r->post_sta & BIT(1)) || (r->post_sta2 & BIT(1)) ||
		    (r->post_ctl & 0x1f) != CONN405_OFF ||
		    r->post_prot || r->post_ack != 0x50000 ||
		    r->post_rst != 1 ||
		    (status == CONN_OK && (post_cg & BIT(24))))
			verify_failed = true;
		if (pin_touched &&
		    (check_mask(h, CONN405_GPIO, 0x480,
				CONN405_PIN24_MASK, pin24_saved) ||
		     check_mask(h, CONN405_GPIO, 0x470,
				CONN405_PIN23_MASK, pin23_saved) ||
		     check_mask(h, CONN405_IOCFG, 0xc00,
				CONN405_IO_MASK, io_saved)))
			pin_restore_failed = true;
		if (ccu_touched &&
		    (h->rd_reg(h->ctx, CONN405_INFRA, CONN405_CCU_OFF,
			       &cur) || cur != ccu_saved))
			ccu_restore_failed = true;
		if (id_checked &&
		    check_mask(h, CONN405_MISC_ON, CONN405_ADIE_RSV,
			       CONN405_ADIE_MASK, id_saved))
			cfg_restore_failed = true;
	}
	if (status != CONN_UNAVAILABLE && status != CONN_BLOCKED) {
		if (cfg_restore_failed)
			status = CONN_CFG_RESTORE_FAIL;
		if (ccu_restore_failed)
			status = CONN_CCU_RESTORE_FAIL;
		if (pin_restore_failed)
			status = CONN_PIN_RESTORE_FAIL;
		if (key_restore_failed)
			status = CONN_KEY_RESTORE_FAIL;
		if (v28_off_failed)
			status = CONN_V28_OFF_FAIL;
		if (v33_off_failed)
			status = CONN_V33_OFF_FAIL;
		if (v18_off_failed)
			status = CONN_V18_OFF_FAIL;
		if (verify_failed)
			status = CONN_VERIFY_FAIL;
	}
	r->status = status;
out:
	h->finish(h->ctx);
}

#ifdef VIRT405
#include "mock405.h"
#else
#include <linux/io.h>
#include <asm/barrier.h>
#include <linux/ioport.h>
#include <linux/sizes.h>
#include <linux/delay.h>
#include <linux/reset.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/regulator/consumer.h>
#include <linux/of_address.h>
#include <linux/firmware.h>
#include <linux/slab.h>
#include <crypto/sha2.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
#include "board.h"
#include "slot-b.h"
#include "layout.h"
#include "view.h"
#include "miel-pwrap.h"
#include "miel-wmt-memory.h"
#include "pulse393-api.h"
#include "rails401-api.h"

struct board_ctx {
	void __iomem *spm;
	void __iomem *infra;
	void __iomem *mcu;
	void __iomem *misc_off;
	void __iomem *misc_on;
	void __iomem *afe;
	void __iomem *rgu;
	void __iomem *gpio;
	void __iomem *iocfg;
	void __iomem *rf;
	bool mcu_region, misc_off_region, misc_on_region, afe_region;
	bool rgu_region, gpio_region, iocfg_region, rf_region;
	struct miel_view view;
	struct reset_control *rst;
	struct device *fwdev;
	bool view_held;
};

static struct board_ctx board;

static void __iomem *board_area(struct board_ctx *b, enum conn405_area area)
{
	switch (area) {
	case CONN405_SPM:
		return b->spm;
	case CONN405_INFRA:
		return b->infra;
	case CONN405_MCU:
		return b->mcu;
	case CONN405_MISC_OFF:
		return b->misc_off;
	case CONN405_MISC_ON:
		return b->misc_on;
	case CONN405_AFE:
		return b->afe;
	case CONN405_RGU:
		return b->rgu;
	case CONN405_GPIO:
		return b->gpio;
	case CONN405_IOCFG:
		return b->iocfg;
	case CONN405_RF:
		return b->rf;
	default:
		return NULL;
	}
}

static int board_rd_reg(void *ctx, enum conn405_area area, u16 off, u32 *value)
{
	struct board_ctx *b = ctx;
	void __iomem *base;

	if (!value)
		return -EINVAL;
	base = board_area(b, area);
	if (!base)
		return -ENODEV;
	*value = readl(base + off);
	return 0;
}

static int board_wr_reg(void *ctx, enum conn405_area area, u16 off, u32 value)
{
	struct board_ctx *b = ctx;
	void __iomem *base;

	base = board_area(b, area);
	if (!base)
		return -ENODEV;
	writel(value, base + off);
	/* Как в vendor spm_write: mb() не даёт чтению увидеть старое значение. */
	mb();
	return 0;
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

static void board_spi_delay(void *ctx)
{
	(void)ctx;
	usleep_range(500, 600);
}

static void board_chip_delay(void *ctx)
{
	(void)ctx;
	usleep_range(20000, 21000);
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

static int board_v18_snapshot(void *ctx, struct conn405_sample *s)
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
	s->v28 = ((supply.request.vcn28 & 1) << 2) |
		 (((supply.status28 >> 1) & 1) << 1) |
		 (supply.status28 & 1);
	s->v33 = ((supply.request.vcn33_wifi & 1) << 3) |
		 ((supply.request.vcn33_bt & 1) << 2) |
		 (((supply.status33 >> 1) & 1) << 1) |
		 (supply.status33 & 1);
	s->vs2 = supply.vs2_code & 0x7f;
	return 0;
}

static int board_v18_switch(void *ctx, bool on)
{
	(void)ctx;
	return miel_pwrap_vcn393_switch(on);
}

static int board_v33_switch(void *ctx, bool on)
{
	(void)ctx;
	return miel_pwrap_vcn33_switch(on);
}

static int board_v28_switch(void *ctx, bool on)
{
	(void)ctx;
	return miel_pwrap_vcn28_switch(on);
}

static int board_rails_profile(void *ctx, u16 *w33, u16 *w28)
{
	struct rails401_profile pf;
	int ret;

	(void)ctx;
	ret = miel_pwrap_rails401_profile(&pf);
	if (ret)
		return ret;
	memcpy(w33, pf.v33, sizeof(pf.v33));
	memcpy(w28, pf.v28, sizeof(pf.v28));
	return 0;
}

static void board_settle(void *ctx)
{
	(void)ctx;
	usleep_range(1000, 1200);
}

struct conn405_emi_part {
	const u8 *data;
	size_t len;
	u32 off;
};

static const u8 mcu_patch_hash[SHA256_DIGEST_SIZE] = {
	0xce, 0xb4, 0x61, 0xdf, 0xc4, 0x12, 0xe1, 0xb3,
	0x1d, 0x9c, 0x64, 0x18, 0x6e, 0xe7, 0x0c, 0x1d,
	0x3f, 0xf5, 0xc8, 0xf5, 0xea, 0xc6, 0xb5, 0xfc,
	0x1d, 0x11, 0x2a, 0x60, 0x70, 0x92, 0x06, 0x4b,
};

static const u8 wifi_patch_hash[SHA256_DIGEST_SIZE] = {
	0xbc, 0x64, 0x21, 0x36, 0xfd, 0x0a, 0x9c, 0x6d,
	0xed, 0x06, 0x53, 0x22, 0x59, 0x55, 0xcb, 0x34,
	0x85, 0x82, 0x1f, 0xf9, 0x01, 0x4f, 0x02, 0x9d,
	0xb8, 0x59, 0x88, 0x2e, 0x7f, 0x1e, 0x58, 0x19,
};

static const u8 ram_code_hash[SHA256_DIGEST_SIZE] = {
	0x6a, 0x8e, 0x9b, 0x2f, 0x8d, 0x52, 0xf0, 0x4d,
	0x71, 0xa0, 0xe0, 0xaf, 0xe2, 0x6e, 0xa0, 0x05,
	0x5d, 0x99, 0xa0, 0xae, 0xa6, 0x40, 0x22, 0xec,
	0x76, 0xc0, 0x1e, 0x1e, 0x9e, 0x52, 0xde, 0x3a,
};

static int board_fw_check(const struct firmware *fw, const u8 *digest,
			  size_t size, u8 code, u32 off)
{
	u8 d[SHA256_DIGEST_SIZE];
	u32 got;

	if (!fw || fw->size != size)
		return -EBADMSG;
	sha256(fw->data, fw->size, d);
	if (memcmp(d, digest, sizeof(d)))
		return -EBADMSG;
	if (fw->data[24] != 17 || fw->data[27] != 240 ||
	    fw->data[31] != code)
		return -EBADMSG;
	got = ((u32)fw->data[25] | ((u32)fw->data[26] << 8)) << 8;
	return got == off ? 0 : -EBADMSG;
}

static int board_fw_ram(const struct firmware *fw,
			struct conn405_emi_part *parts)
{
	static const u8 tail[5] = { 0x0e, 0x00, 0x05, 0x02, 0x01 };
	const u8 *p;
	size_t pos = 0;
	u8 d[SHA256_DIGEST_SIZE];
	int i, n = 0;
	u32 addr, len;

	if (!fw || fw->size != 691064)
		return -EBADMSG;
	sha256(fw->data, fw->size, d);
	if (memcmp(d, ram_code_hash, sizeof(d)) ||
	    memcmp(fw->data + fw->size - 36, tail, sizeof(tail)))
		return -EBADMSG;
	for (i = 0; i < 5; i++) {
		p = fw->data + fw->size - 236 + i * 40;
		addr = p[16] | (p[17] << 8) | (p[18] << 16) |
		       ((u32)p[19] << 24);
		len = p[20] | (p[21] << 8) | (p[22] << 16) |
		      ((u32)p[23] << 24);
		if (len > fw->size - 376 || pos > fw->size - 376 - len)
			return -EBADMSG;
		if ((p[24] & 128) && !(p[24] & 64)) {
			if (n >= 2 || addr < 0xf0000000u)
				return -EBADMSG;
			parts[n].data = fw->data + pos;
			parts[n].len = len;
			parts[n].off = addr - 0xf0000000u;
			n++;
		}
		pos += len;
	}
	if (pos != fw->size - 376 || n != 2 ||
	    parts[0].off != 0x2f0000u || parts[1].off != 0x386000u ||
	    parts[0].len > 0x386000u - 0x2f0000u ||
	    parts[1].len > CONN405_EMI_SIZE - 0x386000u)
		return -EBADMSG;
	return 0;
}

static int board_emi_verify(void __iomem *emi,
			    const struct conn405_emi_part *part)
{
	u8 *buf;
	size_t pos = 0;
	int ret = 0;

	buf = kmalloc(SZ_4K, GFP_KERNEL);
	if (!buf)
		return -ENOMEM;
	while (pos < part->len) {
		size_t n = min_t(size_t, part->len - pos, SZ_4K);

		memcpy_fromio(buf, emi + pos, n);
		if (memcmp(buf, part->data + pos, n)) {
			ret = -EIO;
			break;
		}
		pos += n;
	}
	kfree(buf);
	return ret;
}

static int board_patch_emi(void *ctx, u16 adie, struct emi405_result *result)
{
	struct board_ctx *b = ctx;
	struct miel_wmt_regions res;
	#ifdef MIEL410
	/* BT-код нужен общей RF-калибровке MT6631. */
	static const u8 bt_hash[SHA256_DIGEST_SIZE] = {
		0x08, 0x9e, 0x40, 0xcd, 0xc7, 0xfc, 0xb7, 0x84,
		0x08, 0xf0, 0x56, 0x97, 0x6b, 0x31, 0x79, 0xe9,
		0xb6, 0x17, 0x64, 0x05, 0x75, 0xfa, 0xa1, 0x75,
		0x01, 0x4d, 0xc2, 0xeb, 0x93, 0xbe, 0x7b, 0x6f,
	};
	struct conn405_emi_part parts[5];
	const struct firmware *bt = NULL;
#else
	struct conn405_emi_part parts[4];
#endif
	const struct firmware *mcu = NULL, *wifi = NULL, *ram = NULL;
	void __iomem *emi;
	int ret, i;
	u32 original[2], target[2], actual[2];
	size_t offset;

	result->mask = 0;
	if (adie != CONN405_PRIMARY)
		return -ENODEV;
	if (miel_wmt_memory_get(&res) || !res.conn ||
	    res.conn_size != (5 * SZ_1M) || !IS_ALIGNED(res.conn, SZ_64K) ||
	    res.conn >> 36)
		return -ENOMEM;
	ret = request_firmware(&mcu, "soc2_2_ram_mcu_2_1_hdr.bin", b->fwdev);
	if (ret)
		goto out;
	ret = request_firmware(&wifi, "soc2_2_ram_wifi_2_1_hdr.bin", b->fwdev);
	if (ret)
		goto out;
	ret = request_firmware(&ram, "WIFI_RAM_CODE_soc2_2_2_1.bin", b->fwdev);
	if (ret)
		goto out;
	ret = board_fw_check(mcu, mcu_patch_hash, 198764, 4, 0);
	if (!ret)
		ret = board_fw_check(wifi, wifi_patch_hash, 243344, 3,
				     0x2a0000);
	if (ret)
		goto out;
	parts[0].data = mcu->data + 48;
	parts[0].len = mcu->size - 48;
	parts[0].off = 0;
	parts[1].data = wifi->data + 48;
	parts[1].len = wifi->size - 48;
	parts[1].off = 0x2a0000;
	if (parts[0].len > 0x2a0000u ||
	    parts[1].len > 0x2f0000u - 0x2a0000u) {
		ret = -EBADMSG;
		goto out;
	}
	ret = board_fw_ram(ram, &parts[2]);
	if (ret)
		goto out;
#ifdef MIEL410
	ret = request_firmware(&bt, "soc2_2_ram_bt_2_1_hdr.bin", b->fwdev);
	if (!ret)
		ret = board_fw_check(bt, bt_hash, 685740, 0, 0x170000);
	if (ret)
		goto out;
	parts[4].data = bt->data + 48;
	parts[4].len = bt->size - 48;
	parts[4].off = 0x170000;
	if (parts[0].len > parts[4].off ||
	    parts[4].len > parts[1].off - parts[4].off) {
		ret = -EBADMSG;
		goto out;
	}
#endif
	emi = ioremap(res.conn, res.conn_size);
	if (!emi) {
		ret = -ENOMEM;
		goto out;
	}
	/* Проверяем оба слова целиком, включая поля других клиентов INFRA. */
	original[0] = readl(b->infra + 0x380);
	original[1] = readl(b->infra + 0x388);
	target[0] = (original[0] & GENMASK(31, 20)) | (res.conn >> 16);
	target[1] = (original[1] & GENMASK(31, 20)) | 0x1000;
	writel(target[0], b->infra + 0x380);
	writel(target[1], b->infra + 0x388);
	actual[0] = readl(b->infra + 0x380);
	actual[1] = readl(b->infra + 0x388);
	for (i = 0; i < 2; i++) {
		result->mapping[2 * i] = original[i] & GENMASK(19, 0);
		result->mapping[2 * i + 1] = actual[i] & GENMASK(19, 0);
	}
	ret = -EIO;
	if (actual[0] != target[0] || actual[1] != target[1])
		goto unmap;
	memset_io(emi, 0, res.conn_size);
	for (offset = 0; offset < res.conn_size; offset += sizeof(u32))
		if (readl(emi + offset))
			goto unmap;
	for (i = 0; i < ARRAY_SIZE(parts); i++)
		memcpy_toio(emi + parts[i].off, parts[i].data, parts[i].len);
	for (i = 0; i < ARRAY_SIZE(parts); i++) {
		ret = board_emi_verify(emi + parts[i].off, &parts[i]);
		if (ret) {
			iounmap(emi);
			goto out;
		}
		/* Маска USB по-прежнему описывает исходные четыре секции. */
		if (i < 4)
			result->mask |= BIT(i);
	}
	ret = 0;
unmap:
	iounmap(emi);
out:
#ifdef MIEL410
	release_firmware(bt);
#endif
	release_firmware(mcu);
	release_firmware(wifi);
	release_firmware(ram);
	return ret;
}

static void __iomem *claim_map(u64 start, size_t size, const char *name,
			       bool *claimed)
{
	if (!request_mem_region(start, size, name))
		return NULL;
	*claimed = true;
	return ioremap(start, size);
}

static void board_finish(struct board_ctx *b)
{
	if (b->rst) {
		reset_control_release(b->rst);
		reset_control_put(b->rst);
	}
	if (b->fwdev)
		put_device(b->fwdev);
	if (b->view_held)
		b->view.end(&b->view);
	if (b->iocfg)
		iounmap(b->iocfg);
	if (b->iocfg_region)
		release_mem_region(0x10002000, SZ_4K);
	if (b->rf)
		iounmap(b->rf);
	if (b->rf_region)
		release_mem_region(0x180c6000, 0x100);
	if (b->gpio)
		iounmap(b->gpio);
	if (b->gpio_region)
		release_mem_region(0x10005000, SZ_4K);
	if (b->rgu)
		iounmap(b->rgu);
	if (b->rgu_region)
		release_mem_region(0x180c0000, 0x288);
	if (b->afe)
		iounmap(b->afe);
	if (b->afe_region)
		release_mem_region(0x180b3000, 0x108);
	if (b->misc_on)
		iounmap(b->misc_on);
	if (b->misc_on_region)
		release_mem_region(0x180c1000, SZ_4K);
	if (b->misc_off)
		iounmap(b->misc_off);
	if (b->misc_off_region)
		release_mem_region(0x180b1000, SZ_4K);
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
	    !disabled("/mtk_lpm") || !disabled("/gpio@10005000") ||
	    !disabled("/pinctrl") || !miel_spm_safe()) {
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
	b->fwdev = &wifi->dev;
	get_device(b->fwdev);
	b->rst = reset_control_get_exclusive_released(b->fwdev, "mcu");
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
	b->mcu = claim_map(0x18002000, SZ_4K, "miel-conn405-mcu",
			   &b->mcu_region);
	b->misc_off = claim_map(0x180b1000, SZ_4K, "miel-conn405-off",
				&b->misc_off_region);
	b->misc_on = claim_map(0x180c1000, SZ_4K, "miel-conn405-on",
			       &b->misc_on_region);
	b->afe = claim_map(0x180b3000, 0x108, "miel-conn405-afe",
			   &b->afe_region);
	b->rgu = claim_map(0x180c0000, 0x288, "miel-conn405-rgu",
			   &b->rgu_region);
	b->gpio = claim_map(0x10005000, SZ_4K, "miel-conn405-gpio",
			    &b->gpio_region);
	b->iocfg = claim_map(0x10002000, SZ_4K, "miel-conn405-iocfg",
			     &b->iocfg_region);
	b->rf = claim_map(0x180c6000, 0x100, "miel-conn405-rf",
			  &b->rf_region);
	if (!b->mcu || !b->misc_off || !b->misc_on || !b->afe || !b->rgu ||
	    !b->gpio || !b->iocfg || !b->rf) {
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

static void capture405(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = &board, .prepare = board_prepare,
		.finish = board_finish_void,
		.rd_reg = board_rd_reg, .wr_reg = board_wr_reg,
		.delay = board_delay, .reset_status = board_reset_status,
		.bindings = board_bindings, .v18_snapshot = board_v18_snapshot,
		.v18_switch = board_v18_switch, .settle = board_settle,
		.v33_switch = board_v33_switch, .v28_switch = board_v28_switch,
		.rails_profile = board_rails_profile,
		.patch_emi = board_patch_emi,
		.mcu_set = board_mcu_set, .poll_delay = board_poll_delay,
		.chip_delay = board_chip_delay, .spi_delay = board_spi_delay,
	};

	run_conn405(&hw, r);
}
#endif

static char sample[768] = "load=unavailable";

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
	case CONN_V33_ON_FAIL:
		return "v33-on-fail";
	case CONN_V33_VERIFY_FAIL:
		return "v33-verify-fail";
	case CONN_V28_ON_FAIL:
		return "v28-on-fail";
	case CONN_V28_VERIFY_FAIL:
		return "v28-verify-fail";
	case CONN_RAIL_VERIFY_FAIL:
		return "rail-verify-fail";
	case CONN_PIN_FAIL:
		return "pin-fail";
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
	case CONN_CCU_FAIL:
		return "ccu-fail";
	case CONN_CHIP_FAIL:
		return "chip-fail";
	case CONN_CFG_FAIL:
		return "cfg-fail";
	case CONN_ADIE_FAIL:
		return "adie-fail";
	case CONN_KEY_FAIL:
		return "key-fail";
	case CONN_FW_LOAD_FAIL:
		return "fw-load-fail";
	case CONN_EMI_FAIL:
		return "emi-fail";
	case CONN_RF_RESTORE_FAIL:
		return "rf-restore-fail";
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
	case CONN_CFG_RESTORE_FAIL:
		return "cfg-restore-fail";
	case CONN_CCU_RESTORE_FAIL:
		return "ccu-restore-fail";
	case CONN_PIN_RESTORE_FAIL:
		return "pin-restore-fail";
	case CONN_KEY_RESTORE_FAIL:
		return "key-restore-fail";
	case CONN_REPROTECT_TIMEOUT:
		return "reprotect-timeout";
	case CONN_RESTORE_TIMEOUT:
		return "restore-timeout";
	case CONN_V18_OFF_FAIL:
		return "v18-off-fail";
	case CONN_V28_OFF_FAIL:
		return "v28-off-fail";
	case CONN_V33_OFF_FAIL:
		return "v33-off-fail";
	case CONN_VERIFY_FAIL:
		return "verify-fail";
	case CONN_BLOCKED:
		return "blocked";
	default:
		return "unavailable";
	}
}

static void format405(char *buf, size_t len, const struct conn_result *r)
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
		  "v18=%u%u%u:%u%u%u:%u%u%u "
		  "v33=%x:%x:%x v28=%x:%x:%x "
		  "raw33=%04x:%04x:%04x:%04x:%04x:%04x "
		  "raw28=%04x:%04x:%04x:%04x pulse=%u%u "
		  "pwr=%u%u:%02x:%05x:%05x:%u%u%u "
		  "act=%u%u:%02x:%05x:%05x:%u%u%u "
		  "rel=%u%u:%02x:%05x:%05x:%u%u%u reprot=%05x:%05x "
		  "key=%08x keyf=%08x keyr=%08x:%08x:%08x:%u ccu=%08x pin=%08x:%08x:%07x "
		  "chip=%08x:%x:%04x:%04x cfg=%03x adie=%04x rf=%02x "
		  "aux=%x:%x:%02x emi=%x emimap=%05x:%05x:%05x:%05x wc=%x mcu=%08x:%08x:%02u:%d:%d "
		  "r=%u%u:%02x:%u%u%u post=%u%u:%02x bus=%05x:%05x rst=%d:%d",
		  status_name(r->status),
		  (r->pre_sta >> 1) & 1, (r->pre_sta2 >> 1) & 1,
		  r->pre_ctl & 0x1f, r->pre_prot, r->pre_ack,
		  r->mid_prot, r->mid_ack,
		  r->v18_pre >> 2 & 1, r->v18_pre >> 1 & 1, r->v18_pre & 1,
		  r->v18_on >> 2 & 1, r->v18_on >> 1 & 1, r->v18_on & 1,
		  r->v18_final >> 2 & 1, r->v18_final >> 1 & 1,
		  r->v18_final & 1,
		  r->v33_pre, r->v33_on, r->v33_final,
		  r->v28_pre, r->v28_on, r->v28_final,
		  r->raw33[0], r->raw33[1], r->raw33[2], r->raw33[3],
		  r->raw33[4], r->raw33[5],
		  r->raw28[0], r->raw28[1], r->raw28[2], r->raw28[3],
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
		  r->key_pre, r->key_final, r->key_first, r->key_last,
		  r->key_probe, r->key_polls, r->ccu_pre,
		  r->pin24_pre, r->pin23_pre,
		  r->io_pre, r->chip_ver, r->chip_cfg, r->chip_hw,
		  r->chip_fw, r->cfg_mask, r->adie, r->rf_status,
		  r->aux28_pre, r->aux33_pre, r->vs2_pre,
		  r->emi.mask, r->emi.mapping[0], r->emi.mapping[1],
		  r->emi.mapping[2], r->emi.mapping[3], r->wc,
		  r->mcu_pre, r->mcu_post, r->mcu_polls,
		  r->mcu_deassert_rst, r->mcu_assert_rst,
		  (r->rest_sta >> 1) & 1, (r->rest_sta2 >> 1) & 1,
		  r->rest_ctl & 0x1f,
		  r->v18_rest >> 2 & 1, r->v18_rest >> 1 & 1, r->v18_rest & 1,
		  (r->post_sta >> 1) & 1, (r->post_sta2 >> 1) & 1,
		  r->post_ctl & 0x1f, r->post_prot, r->post_ack,
		  r->pre_rst, r->post_rst);
}

static int show405(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "%s\n", sample);
}

static const struct kernel_param_ops ops405 = { .get = show405 };
module_param_cb(state, &ops405, NULL, 0400);

static int __init conn405_init(void)
{
	struct conn_result result;

	capture405(&result);
	format405(sample, sizeof(sample), &result);
	return 0;
}

static void __exit conn405_exit(void) {}
module_init(conn405_init);
module_exit(conn405_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur CONNSYS with SPM key write, rails and EMI patches");
