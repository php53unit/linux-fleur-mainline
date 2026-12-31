/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/bitfield.h>
struct miel_facts {
	u64 epoch, power_epoch, clock_epoch;
	bool powered, deisolated, bus_open, permitted, exclusive, drained;
	bool clock_valid, running, axi_running, self_running;
	u32 infra2, infra3, cfg5, cfg0;
	u8 sspm_parent, axi_parent;
	/* Только отдельное свидетельство службы, а не ответ платформы. */
	u64 service_epoch, service_seq;
	u64 pm_grant, grant_epoch, grant_seq;
};

struct miel_owner {
	struct miel_facts live;
	u64 epoch, prior_seq;
	u8 sspm, axi;
	bool held, revoked;
};

static int owner_check244(const struct miel_owner *o)
{
	const struct miel_facts *f = &o->live;
	u8 sspm, axi;

	if (!f->epoch || !f->clock_valid || f->infra2 == U32_MAX ||
	    f->infra3 == U32_MAX || f->cfg0 == U32_MAX || f->cfg5 == U32_MAX)
		return -ENODATA;
	if (o->revoked || f->power_epoch != f->epoch || f->clock_epoch != f->epoch ||
	    (o->held && o->epoch != f->epoch))
		return -ESTALE;
	if (!f->powered || !f->deisolated || !f->bus_open ||
	    (f->infra2 & (BIT(15) | BIT(17))) || (f->infra3 & (BIT(3) | BIT(4))) ||
	    !f->running || !f->axi_running || !f->self_running)
		return -EHOSTDOWN;
	sspm = FIELD_GET(GENMASK(18, 16), f->cfg5);
	axi = FIELD_GET(GENMASK(1, 0), f->cfg0);
	if (sspm > 4 || sspm != f->sspm_parent || axi != f->axi_parent ||
	    (o->held && (o->sspm != sspm || o->axi != axi)))
		return -ESTALE;
	if (!f->permitted || !f->exclusive || !f->drained)
		return -EACCES;
	return 0;
}
