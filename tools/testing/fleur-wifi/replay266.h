/* SPDX-License-Identifier: GPL-2.0 */
/* Включается только в адаптер QEMU. Состояние живёт до выгрузки miel-emi. */
static unsigned int replay266;
module_param(replay266, uint, 0400);
static DEFINE_MUTEX(lock266);
static unsigned int compared266;

static int compare266(struct miel_transport *bus, const struct miel_packet *tx,
		      struct miel_packet *rx)
{
	if (compared266 >= ARRAY_SIZE(groups264))
		return -EALREADY;
	*rx = groups264[compared266];
	/* В третьем сценарии чтение последней группы показывает другой APC. */
	if (replay266 == 3 && compared266 == 3)
		rx->apc ^= 1;
	if (memcmp(rx, tx, sizeof(*tx)))
		return -ESTALE;
	compared266++;
	return 0;
}

static int submit266(struct emimpu_region_t *r)
{
	struct miel_transport reader = { .exchange = compare266 };
	int rc;

	guard(mutex)(&lock266);
	if (bus264.failed)
		return -EUCLEAN;
	if (!bus264.locked || replay266 == 1)
		return miel_submit(&bounds, r, &bus264);
	if (received264 != 4)
		return -EUCLEAN;
	rc = miel_submit(&bounds, r, &reader);
	if (rc)
		bus264.failed = true;
	pr_info("MIEL19 V266 checked=%u stored=%u rc=%d\n", compared266, received264, rc);
	return rc;
}
