// SPDX-License-Identifier: GPL-2.0-only
#include "gps-api343.h"

typedef typeof(&miel_gps_guard_v343) gps_fn343;
typedef int (*check_fn343)(const struct miel_wmt_regions *);

static int sample343(gps_fn343 fn, u64 epoch)
{
	struct gps_sample343 s = { .epoch = epoch };
	int rc = fn(GPS_SAMPLE343, &s);

	if (rc)
		return rc;
	if (s.epoch != epoch)
		return -ESTALE;
	if (s.known != GPS_ALL343)
		return -ENODATA;
	if (!(s.confirmed & GPS_FRESH343))
		return -ESTALE;
	return s.confirmed == GPS_ALL343 ? 0 : -EBUSY;
}

static int guard343(gps_fn343 fn, check_fn343 check, const struct miel_wmt_regions *dt)
{
	struct gps_sample343 session = {};
	int rc, after, end;

	if (!fn)
		return -ENODATA;
	rc = fn(GPS_BEGIN343, &session);
	if (rc)
		return rc;
	rc = session.epoch ? sample343(fn, session.epoch) : -ESTALE;
	if (!rc) {
		rc = check(dt);
		/* Отзыв доказательства делает даже завершённый снимок непригодным. */
		after = sample343(fn, session.epoch);
		if (after)
			rc = after;
	}
	end = fn(GPS_END343, &session);
	return end ?: rc;
}

static int live343(const struct miel_wmt_regions *dt)
{
	struct device_node *gps;
	gps_fn343 fn;
	int rc;

#ifdef VIRT340
	gps = of_find_node_by_path("/chosen/v65/gps@18c00000");
#else
	gps = of_find_node_by_path("/gps@18c00000");
#endif
	/* status и наличие драйвера описывают Linux, а не покой GPS/DMA. */
	pr_info("FLEUR343 gps_node=%d available=%d bound=%d\n", !!gps,
		gps && of_device_is_available(gps), bound339(gps));
	of_node_put(gps);
	fn = symbol_get(miel_gps_guard_v343);
	rc = guard343(fn, inspect340, dt);
	if (fn)
		symbol_put(miel_gps_guard_v343);
	else
		pr_info("FLEUR343 stop=gps-provider-absent l1=unknown l5=unknown dma=unknown power=untouched\n");
	return rc;
}

#if defined(VIRT340) && !defined(TEST348)
#include "virt343.h"
#endif
