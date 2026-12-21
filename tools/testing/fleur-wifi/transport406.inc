// SPDX-License-Identifier: GPL-2.0-only
#include <linux/mutex.h>
#include <linux/sched.h>
#include "transport406.h"

static DEFINE_MUTEX(binding406_lock);
static struct miel_transport *binding406_transport;
static struct task_struct *binding406_task;

int miel_emi_run406(struct miel_transport *transport, int (*fn)(void *), void *ctx)
{
	int ret;

	if (!transport || !transport->exchange || !fn)
		return -EINVAL;
	if (!mutex_trylock(&binding406_lock))
		return -EBUSY;

	/* Другие задачи видят только отказ. Ссылку использует задача,
	 * которая установила её и очистит после выполнения callback. */
	binding406_transport = transport;
	WRITE_ONCE(binding406_task, current);
	ret = fn(ctx);
	WRITE_ONCE(binding406_task, NULL);
	binding406_transport = NULL;
	mutex_unlock(&binding406_lock);
	return ret;
}
EXPORT_SYMBOL_GPL(miel_emi_run406);

static int submit406(const struct miel_bounds *mem, const struct emimpu_region_t *region)
{
	if (READ_ONCE(binding406_task) != current)
		return -EACCES;
	return miel_submit(mem, region, binding406_transport);
}
