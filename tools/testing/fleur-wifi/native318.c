// SPDX-License-Identifier: GPL-2.0-only
/* Для компоновки с владельцем WMT. Нет автозапуска и внешнего ABI. */
#include "emi318.h"

static int check_owner318(struct session318 *s, unsigned int step)
{
	struct adapter318 *a = container_of(s, struct adapter318, session);

	return a->owner(a, step);
}

static int native318(struct miel_transport *bus, const struct miel_packet *tx,
		     struct miel_packet *rx)
{
	return exchange318(&container_of(bus, struct adapter318, bus)->session, tx, rx);
}

/* Принимаем только новый обнулённый экземпляр. Повторный init не снимает отказ. */
struct miel_transport *init318(struct adapter318 *a, const struct miel_bounds *mem,
			       const struct image318 *initial, owner318_fn validate)
{
	if (!a || !mem || !initial || !validate || a->bus.exchange ||
	    miel_emi_check(mem->conn, mem->wifi))
		return NULL;
	mutex_init(&a->session.guard);
	a->session.mem = mem;
	a->session.expected = *initial;
	a->owner = validate;
	a->session.validate = check_owner318;
	a->bus.exchange = native318;
	return &a->bus;
}
