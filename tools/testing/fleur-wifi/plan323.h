// SPDX-License-Identifier: GPL-2.0-only
/* Только virt. Обе области уже покрывают общие страницы, границы неизменны. */
static bool order323(const u32 target[2], unsigned int code, bool unchanged)
{
	u32 apc[2][2] = { { 0xb6db6d, 0xb6db6d }, { 0xb6db6d, 0xb6db6d } };
	unsigned int i;

	if (unchanged)
		apc[0][0] = apc[1][0] = target[0];
	for (i = 0; i < 4; i++, code >>= 2) {
		unsigned int region = (code >> 1) & 1, group = code & 1;

		apc[region][group] = target[group];
		if (memcmp(apc[0], apc[1], sizeof(apc[0])))
			return false;
	}
	return true;
}

/* Свидетельство внешнего владельца моделируем отдельно от содержимого APC.
 * Оно относится к этому сеансу и снимку после последнего изменения. */
struct proof323 {
	bool exclusive, idle, gps_known, trusted, locked;
	u32 region, epoch, sequence;
};

static bool reuse323(const struct proof323 *p, const struct image318 *snapshot,
		     const u32 gps[4])
{
	unsigned int i;

	if (!p->exclusive || !p->idle || !p->gps_known || !p->trusted ||
	    !p->locked || p->region != 18 || p->epoch != 1 || p->sequence != 4)
		return false;
	for (i = 0; i < 2; i++) {
		const struct reserved_mem *pool = i ? bounds.wifi : bounds.conn;
		const u32 *f = snapshot->field[i];

		if (f[0] != (pool->base - 0x40000000) >> 16 ||
		    f[1] != (pool->base + pool->size - 1 - 0x40000000) >> 16 ||
		    f[2] != 0xb6da28 || f[3] != 0xb6db6d)
			return false;
	}
	return gps[0] == snapshot->field[0][0] + 64 &&
	       gps[1] == snapshot->field[0][1] &&
	       gps[2] == snapshot->field[0][2] && gps[3] == snapshot->field[0][3];
}

static int check323(void)
{
	const u32 target[] = { groups264[1].apc, groups264[0].apc };
	struct image318 image;
	unsigned int code, i, seen, orders = 0, same = 0, accepted = 0;
	u32 gps[4];
	struct proof323 p;

	for (code = 0; code < 256; code++) {
		seen = 0;
		for (i = 0; i < 4; i++)
			seen |= BIT((code >> (2 * i)) & 3);
		if (seen != 15)
			continue;
		orders++;
		if (order323(target, code, false))
			return -EINVAL;
		same += order323(target, code, true);
	}
	if (orders != 24 || same != 24)
		return -EINVAL;

	/* Строим ожидаемый профиль из пакетов гостя, без чтения флага ATF. */
	for (i = 0; i < 2; i++) {
		const struct miel_packet *low = &groups264[2 * i + 1];

		image.field[i][0] = (low->start & 0xffffff) - 0x4000;
		image.field[i][1] = (low->end & 0xffffff) - 0x4000;
		image.field[i][2] = low->apc & 0xffffff;
		image.field[i][3] = groups264[2 * i].apc;
	}
	memcpy(gps, image.field[0], sizeof(gps));
	gps[0] += 64;
	for (code = 0; code < 256; code++) {
		p = (struct proof323) {
			.exclusive = code & 1, .idle = code & 2, .gps_known = code & 4,
			.trusted = code & 8, .locked = code & 16,
			.region = code & 32 ? 18 : 27, .epoch = code & 64 ? 1 : 0,
			.sequence = code & 128 ? 4 : 3,
		};
		accepted += reuse323(&p, &image, gps);
	}
	if (accepted != 1 || !reuse323(&p, &image, gps))
		return -EINVAL;
	/* Даже при полном свидетельстве изменение любого поля отменяет решение. */
	for (i = 0; i < 12; i++) {
		u32 *word = i < 8 ? &image.field[i / 4][i % 4] : &gps[i - 8];

		*word ^= 1;
		if (reuse323(&p, &image, gps))
			return -EINVAL;
		*word ^= 1;
	}
	if (writes318)
		return -EINVAL;
	pr_info("MIEL19 V323 orders=24 transitions=0 unchanged=24 evidence=1/256 writes=0\n");
	return 0;
}
