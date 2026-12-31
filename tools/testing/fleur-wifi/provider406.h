// SPDX-License-Identifier: GPL-2.0-only
#include <linux/sched.h>
#include <linux/spinlock.h>
#include "lease342.h"
#include "owner406.h"

static DEFINE_SPINLOCK(wmt_guard);
static struct task_struct *wmt_owner;
static bool wmt_blocked;

/* После неподтверждённого отката нельзя выдать резервы другому
 * клиенту или сбросить запрет выгрузкой поставщика. */
int miel_wmt_memory_block406(void)
{
	unsigned long flags;
	int ret = 0;

	spin_lock_irqsave(&wmt_guard, flags);
	if (wmt_owner != current) {
		ret = -EPERM;
	} else if (!wmt_blocked) {
		__module_get(THIS_MODULE);
		wmt_blocked = true;
	}
	spin_unlock_irqrestore(&wmt_guard, flags);
	return ret;
}
EXPORT_SYMBOL_GPL(miel_wmt_memory_block406);

/* Старый API выдаёт только границы. При конкуренции не оставляем
 * вызывающему значения предыдущего успешного снимка. */
int miel_wmt_memory_get(struct miel_wmt_regions *out)
{
	unsigned long flags;
	int rc;

	if (!out)
		return -EINVAL;
	spin_lock_irqsave(&wmt_guard, flags);
	if (wmt_blocked || (wmt_owner && wmt_owner != current)) {
		*out = (struct miel_wmt_regions){};
		rc = wmt_blocked ? -EUCLEAN : -EBUSY;
	} else {
		rc = snapshot342(out);
	}
	spin_unlock_irqrestore(&wmt_guard, flags);
	return rc;
}

int miel_wmt_memory_session(miel_wmt_session_fn fn, void *arg)
{
	struct miel_wmt_regions pools;
	unsigned long flags;
	int rc;

	if (!fn)
		return -EINVAL;
	if (in_interrupt() || irqs_disabled())
		return -EWOULDBLOCK;
	spin_lock_irqsave(&wmt_guard, flags);
	rc = wmt_blocked ? -EUCLEAN : wmt_owner ? -EBUSY : snapshot342(&pools);
	if (!rc)
		wmt_owner = current;
	spin_unlock_irqrestore(&wmt_guard, flags);
	if (rc)
		return rc;

	/* Обработчик может спать и повторно читать границы через старый API. */
	rc = fn(&pools, arg);
	spin_lock_irqsave(&wmt_guard, flags);
	wmt_owner = NULL;
	spin_unlock_irqrestore(&wmt_guard, flags);
	return rc;
}
EXPORT_SYMBOL_GPL(miel_wmt_memory_session);
