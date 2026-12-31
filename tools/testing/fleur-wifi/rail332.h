// SPDX-License-Identifier: GPL-2.0-only
#ifdef VIRT318
struct port58;
static void peer58(struct port58 *, bool);
#define MIEL_TEST58
#include "wacs332.inc"
#endif
#include "transport332.inc"
#include "../refs/sspm/pmic_ipi.h"
#include "../refs/sspm/pmic_ipi_service_id.h"
#include "fields332.inc"

struct power332 {
	struct start331 path;
	struct port58 port;
	int (*domain)(struct start331 *, enum phase331, bool);
	struct state77 saved, expected;
	bool touched, blocked;
};

static int update332(struct power332 *r, int i, bool on)
{
	const typeof(steps77[0]) *f = &steps77[i];
	struct port58 *p = &r->port;
	struct state77 seen, next = r->expected;
	u16 *word = &next.word[f->index];
	u32 value = on ? f->value : r->saved.word[f->index] & f->mask;
	u32 msg[] = { MAIN_PMIC_WRITE_REGISTER, addr77[f->index], value, f->mask, 0 };
	int rc;

	*word = (*word & ~f->mask) | value;
	if (!on && *word == r->expected.word[f->index])
		return 0;
	if (!clean58(p) || read77(p, &seen) || !matches77(&seen, r->expected))
		goto uncertain;
	r->touched = true;
	rc = transfer58(p, true, msg);
	/* ACK не подтверждает состояние LDO. Без барьера не отправляем даже откат. */
	if (p->uncertain || !clean58(p))
		goto uncertain;
	if (i == (on ? 4 : 0))
		usleep_range(300, 450);
	if (read77(p, &seen) || !clean58(p))
		goto uncertain;
	if (matches77(&seen, next))
		r->expected = next;
	else if (matches77(&seen, r->expected))
		return rc ?: -EIO;
	else
		goto uncertain;
	if (rc)
		return rc;
	if (on && i == 4 && (seen.word[CON1] & 0xc000) != 0xc000)
		return -EIO;
	if (!on && !i && memcmp(&seen, &r->saved, sizeof(seen)))
		goto uncertain;
	return 0;
uncertain:
	r->blocked = true;
	return -EUCLEAN;
}

static int switch332(struct start331 *path, enum phase331 phase, bool on)
{
	struct power332 *r = container_of(path, struct power332, path);
	struct port58 *p = &r->port;
	int i, rc;

	if (r->blocked)
		return -EUCLEAN;
	if (phase != RAIL331)
		return r->domain(path, phase, on);
	if (on) {
		if (!clean58(p))
			return -EBUSY;
		rc = read77(p, &r->saved);
		if (rc || !off77(&r->saved))
			return rc ?: -EBUSY;
		r->expected = r->saved;
	} else if (!r->touched) {
		return 0;
	}
	for (i = on ? 0 : 4; i >= 0 && i < 5; i += on ? 1 : -1) {
		rc = update332(r, i, on);
		if (rc)
			return rc;
	}
	if (!on)
		r->touched = false;
	return 0;
}

/* Один обнулённый экземпляр на эксклюзивный сеанс владельца SSPM.
 * Владелец предоставляет проверенные окна и независимый барьер drained. */
static __used int run332(struct session318 *s, struct power332 *r)
{
	struct port58 *p;

	if (!r || !r->domain)
		return -EINVAL;
	p = &r->port;
	if (!p->owns || !p->drained || !p->box[0] || !p->box[2] ||
	    !p->set[0] || !p->set[1] || !p->clr || p->uncertain ||
	    atomic_xchg(&p->used, 1))
		return -EACCES;
	p->begin = miel_pwrap_view_begin;
	r->path.switch_power = switch332;
	return run331(s, &r->path);
}
