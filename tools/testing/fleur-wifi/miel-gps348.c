// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/sched.h>
#include "gps348.h"

static DEFINE_MUTEX(gate);
static struct task_struct *holder;
static typeof(&miel_gps_owner_v348) owner;
static u64 epoch;

int miel_gps_guard_v343(enum gps_op343 op, struct gps_sample343 *s)
{
	int rc;

	if (!s)
		return -EINVAL;
	if (op == GPS_BEGIN343) {
		if (!mutex_trylock(&gate))
			return -EBUSY;
		/* Ссылка на один и тот же модуль удерживается до конца проверки. */
		owner = symbol_get(miel_gps_owner_v348);
		if (!owner) {
			pr_info("FLEUR348 stop=gps-owner-absent\n");
			mutex_unlock(&gate);
			return -ENODATA;
		}
		*s = (struct gps_sample343){};
		rc = owner(op, s);
		if (!rc && s->epoch) {
			epoch = s->epoch;
			WRITE_ONCE(holder, current);
			return 0;
		}
		if (!rc) {
			owner(GPS_END343, s);
			rc = -ESTALE;
		}
	} else {
		if (READ_ONCE(holder) != current)
			return -EPERM;
		if (op == GPS_SAMPLE343) {
			if (s->epoch != epoch)
				return -ESTALE;
			s->known = s->confirmed = 0;
			return owner(op, s);
		}
		if (op != GPS_END343)
			return -EINVAL;
		/* Освобождаем исходный захват даже при повреждении поколения. */
		rc = s->epoch == epoch ? 0 : -ESTALE;
		s->epoch = epoch;
		rc = owner(op, s) ?: rc;
		WRITE_ONCE(holder, NULL);
	}
	symbol_put(miel_gps_owner_v348);
	owner = NULL;
	mutex_unlock(&gate);
	return rc;
}
EXPORT_SYMBOL_GPL(miel_gps_guard_v343);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur GPS owner session adapter");
