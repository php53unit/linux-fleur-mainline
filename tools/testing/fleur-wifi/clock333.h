// SPDX-License-Identifier: GPL-2.0-only
#include "scpsys333.inc"

struct conn333 {
	struct power332 power;
	struct sp_pair *sp;
	int (*resources)(struct start331 *);
	int (*reset)(struct start331 *, bool);
	bool clock_on, domain_on;
};

static struct conn333 *conn333_of(struct start331 *path)
{
	struct power332 *r = container_of(path, struct power332, path);

	return container_of(r, struct conn333, power);
}

/* Принимаем только полностью защищённый домен. Остаточный ACK без
 * соответствующего запроса не даёт права восстанавливать чужой профиль. */
static int state333(struct conn333 *c)
{
	struct sp_pair *p = c->sp;
	int rc = sp_settled(p);

	lockdep_assert_held(&p->lock);
	if (rc)
		return rc;
	if (p->gated != !c->clock_on || p->ctl != (c->domain_on ? SP_ON : SP_OFF) ||
	    p->prot != (c->domain_on ? 0 : SP_ALL))
		return -ESTALE;
	return 0;
}

static int preflight333(struct start331 *path)
{
	struct conn333 *c = conn333_of(path);
	int rc = c->resources(path);

	if (rc)
		return rc;
	guard(mutex)(&c->sp->lock);
	return state333(c);
}

static int domain333(struct start331 *path, enum phase331 phase, bool on)
{
	struct conn333 *c = conn333_of(path);
	struct sp_pair *p = c->sp;
	int rc;

	/* Сброс MCU имеет отдельного владельца, не вызываем его под lock. */
	if (phase == RELEASE331) {
		scoped_guard(mutex, &p->lock) {
			if (!c->domain_on || state333(c))
				return -EUCLEAN;
		}
		return c->reset(path, on);
	}
	guard(mutex)(&p->lock);
	rc = state333(c);
	if (rc)
		return rc;
	if (phase == CLOCK331 && !c->domain_on) {
		if (c->clock_on == on)
			return on ? -EBUSY : 0;
		rc = sp_gate(p, !on);
		if (!rc)
			c->clock_on = on;
	} else if (phase == DOMAIN331 && c->clock_on) {
		if (c->domain_on == on)
			return on ? -EBUSY : 0;
		rc = sp_domain(p, on);
		if (!rc)
			c->domain_on = on;
	} else {
		return -EINVAL;
	}
	/* При частичном переходе не выдаём встречный запрос и не снимаем VCN18. */
	if (rc || state333(c)) {
		p->blocked = true;
		return rc ?: -EUCLEAN;
	}
	return 0;
}

/* Один экземпляр на запуск. Владелец исключает параллельные операции
 * CCF и удерживает окна INFRA/SPM до подтверждённого завершения stop331. */
static __used int run333(struct session318 *s, struct conn333 *c)
{
	struct sp_pair *p;

	if (!c || !c->resources || !c->reset || c->clock_on || c->domain_on)
		return -EINVAL;
	p = c->sp;
	if (!p || !p->allowed || !p->accepted || !p->read || !p->write || !p->delay)
		return -EACCES;
	c->power.path.resources = preflight333;
	c->power.domain = domain333;
	return run332(s, &c->power);
}
