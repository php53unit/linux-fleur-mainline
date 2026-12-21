// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_LIVE_OWNER406_H
#define MIEL_LIVE_OWNER406_H

#include "gen4m-live406.h"
#include "axi-drain406.h"
#include "dma406.h"
#include "axi-snapshot406.h"

struct live_evidence406 {
	u64 epoch;
	bool exclusive, powered, emi27_verified, emi18_verified, emi18_locked;
	struct dma406_sample dma[2];
	struct axi_drain406 drain;
};

struct live_owner406 {
	struct axi_capture406 axi_debug;
	void *ctx;
	u64 epoch;
	int (*sample)(void *ctx, struct live_evidence406 *out);
	int (*use)(void *ctx);
	int (*quiesce)(void *ctx);
};

/* Все свидетельства относятся к одному сеансу. Блокировка EMI 18
 * передаётся отдельно от прочитанных прав APC. */
static int live_evidence406_read(struct live_owner406 *o, struct live_evidence406 *s)
{
	int ret = o->sample(o->ctx, s);

	if (ret)
		return ret;
	if (!s->epoch || s->epoch != o->epoch)
		return -ESTALE;
	if (!s->exclusive || !s->powered ||
	    !s->emi27_verified || !s->emi18_verified || !s->emi18_locked)
		return -EACCES;
	return 0;
}

static int live_owner406_check(void *ctx)
{
	struct live_evidence406 s = {};

	return live_evidence406_read(ctx, &s);
}

static int live_owner406_use(void *ctx)
{
	struct live_owner406 *o = ctx;
	int ret = live_owner406_check(ctx);

	return ret ?: o->use(o->ctx);
}

static int live_owner406_quiesce(void *ctx)
{
	struct live_owner406 *o = ctx;

	/* Остановить потребителя нужно даже при потере доказательства сеанса. */
	return o->quiesce(o->ctx);
}

static int live_owner406_stopped(void *ctx)
{
	struct live_evidence406 s = {};
	int ret = live_evidence406_read(ctx, &s);

	if (!ret)
		ret = dma406_stopped(&s.dma[0], &s.dma[1]);
	return ret ?: axi_drain406_check(&s.drain);
}

static int live_owner406_ops(struct live_owner406 *o, struct miel_gen4m_live406 *ops)
{
	if (!o || !ops || !o->epoch || !o->sample || !o->use || !o->quiesce)
		return -ENODATA;
	*ops = (struct miel_gen4m_live406) {
		.ctx = o, .check = live_owner406_check, .use = live_owner406_use,
		.quiesce = live_owner406_quiesce, .stopped = live_owner406_stopped,
		.axi_debug = &o->axi_debug,
	};
	return 0;
}
#endif
