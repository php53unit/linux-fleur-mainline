// SPDX-License-Identifier: GPL-2.0-only
/* Локальная модель не экспортирует символ аппаратного владельца. */
static struct {
	u32 missing, busy;
	int reads, checks, ends;
	bool held, late, changed, deny;
} gps_test343;

static int model343(enum gps_op343 op, struct gps_sample343 *s)
{
	typeof(gps_test343) *t = &gps_test343;

	if (op == GPS_BEGIN343) {
		if (t->held || t->deny)
			return -EBUSY;
		t->held = true;
		s->epoch = 12;
		return 0;
	}
	if (!t->held || s->epoch != 12)
		return -EINVAL;
	if (op == GPS_END343) {
		t->held = false;
		t->ends++;
		return 0;
	}
	t->reads++;
	s->known = GPS_ALL343;
	s->confirmed = GPS_ALL343;
	if (!t->late || t->reads == 2) {
		s->known &= ~t->missing;
		s->confirmed &= ~(t->missing | t->busy);
		if (t->changed)
			s->epoch++;
	}
	return 0;
}

static int check343(const struct miel_wmt_regions *dt)
{
	if (!gps_test343.held || gps_test343.reads != 1)
		return -EINVAL;
	gps_test343.checks++;
	return -EACCES;
}

static int test343(const struct miel_wmt_regions *dt)
{
	typeof(gps_test343) *t = &gps_test343;
	int i, rc;

	/* Поставщика в госте нет. Сначала проверяем настоящий путь отказа. */
	if (live343(dt) != -ENODATA)
		return -EINVAL;
	for (i = 0; i < 24; i++) {
		u32 bit = BIT(i % 8);
		int expected = i < 8 ? -ENODATA : bit == GPS_FRESH343 ? -ESTALE : -EBUSY;

		memset(t, 0, sizeof(*t));
		t->missing = i < 8 ? bit : 0;
		t->busy = i >= 8 ? bit : 0;
		t->late = i >= 16;
		rc = guard343(model343, check343, dt);
		if (rc != expected || t->held || t->ends != 1 ||
		    t->checks != t->late || t->reads != 1 + t->late)
			return -EINVAL;
	}
	memset(t, 0, sizeof(*t));
	t->deny = true;
	if (guard343(model343, check343, dt) != -EBUSY || t->ends || t->checks)
		return -EINVAL;
	t->deny = false;
	t->changed = t->late = true;
	if (guard343(model343, check343, dt) != -ESTALE || t->ends != 1 || t->held)
		return -EINVAL;
	memset(t, 0, sizeof(*t));
	rc = guard343(model343, inspect340, dt);
	if (rc != -EACCES || t->reads != 2 || t->ends != 1 || t->held)
		return -EINVAL;
	pr_info("MIEL19 V343 absent=1 unknown=8 denied=8 lost=8 busy=1 epoch=1 emi=1 power=denied\n");
	return rc;
}
