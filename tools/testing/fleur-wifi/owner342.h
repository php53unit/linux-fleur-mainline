// SPDX-License-Identifier: GPL-2.0-only
#include "lease342.h"
#include "context341.h"

#if defined(OBSERVE351) && defined(GPS343)
#error "Observation must be independent of the GPS guard"
#endif
#ifdef GPS343
#include "gps343.h"
#endif

static int held342(const struct miel_wmt_regions *pools, void *arg)
{
	const struct miel_wmt_regions *dt = arg;
	int rc;

	if (memcmp(pools, dt, sizeof(*dt)))
		return -ESTALE;
	rc = context341(dt);
	if (rc)
		return rc;
#if defined(GPS343) && defined(VIRT340) && !defined(TEST348)
	rc = test343(dt);
#elif defined(GPS343)
	rc = live343(dt);
#else
	rc = inspect340(dt);
#endif
	/* При изменении привязки результат снимка больше не относится к сеансу. */
	return context341(dt) ?: rc;
}

#ifdef VIRT340
#include <linux/workqueue.h>

struct race342 {
	struct work_struct work;
	int claim, read;
	bool cleared;
};

static int unexpected342(const struct miel_wmt_regions *pools, void *arg)
{
	return -EIO;
}

static void competing342(struct work_struct *work)
{
	struct race342 *r = container_of(work, struct race342, work);
	struct miel_wmt_regions other;

	memset(&other, 0xff, sizeof(other));
	r->claim = miel_wmt_memory_session(unexpected342, NULL);
	r->read = miel_wmt_memory_get(&other);
	r->cleared = !memchr_inv(&other, 0, sizeof(other));
}

static int race342(const struct miel_wmt_regions *pools, void *arg)
{
	struct race342 race = {};
	struct miel_wmt_regions copy;

	if (miel_wmt_memory_get(&copy) || memcmp(&copy, pools, sizeof(copy)) ||
	    miel_wmt_memory_session(unexpected342, NULL) != -EBUSY)
		return -EINVAL;
	INIT_WORK_ONSTACK(&race.work, competing342);
	if (!schedule_work(&race.work)) {
		destroy_work_on_stack(&race.work);
		return -EIO;
	}
	flush_work(&race.work);
	destroy_work_on_stack(&race.work);
	if (race.claim != -EBUSY || race.read != -EBUSY || !race.cleared)
		return -EINVAL;
	return 0;
}
#endif

static int inspect342(struct miel_wmt_regions *dt)
{
	int rc;

#ifdef VIRT340
	if (miel_wmt_memory_session(NULL, NULL) != -EINVAL ||
	    miel_wmt_memory_session(race342, NULL) ||
	    miel_wmt_memory_session(unexpected342, NULL) != -EIO)
		return -EINVAL;
#endif
	rc = miel_wmt_memory_session(held342, dt);
#ifdef VIRT340
#if defined(TEST348) || defined(OBSERVE351)
	pr_info("FLEUR342 session-rc=%d iomem=untouched power=untouched\n", rc);
	if (rc == -ENODATA)
		return rc;
#endif
	if (rc != -EACCES || miel_wmt_memory_session(race342, NULL))
		return -EINVAL;
	pr_info("MIEL19 V342 pools=2 nested=blocked worker=blocked retry=ok iomem=untouched power=denied\n");
#else
	pr_info("FLEUR342 session-rc=%d iomem=untouched power=untouched\n", rc);
#endif
	return rc;
}
