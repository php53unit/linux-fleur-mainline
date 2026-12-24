// SPDX-License-Identifier: GPL-2.0-only
#include "lease342.h"

#include "owner406.h"

/* Worker получает копию геометрии: старый API привязан к задаче,
 * которая открыла сеанс. Копия действительна до возврата probe406_run. */
struct leased_probe406 {
	struct probe406 op;
	struct miel_wmt_regions pools;
	unsigned long timeout;
};

static int leased_probe406_callback(const struct miel_wmt_regions *pools, void *ctx)
{
	struct leased_probe406 *p = ctx;
	int ret;

	p->pools = *pools;
	ret = probe406_run(&p->op, p->timeout);
	p->pools = (struct miel_wmt_regions){};
	if (p->op.blocked && miel_wmt_memory_block406())
		return -EPERM;
	return ret;
}

static int leased_probe406_run(struct leased_probe406 *p)
{
	return miel_wmt_memory_session(leased_probe406_callback, p);
}
