/* SPDX-License-Identifier: GPL-2.0 */
/* Повтор из AXI сверяет только две группы Wi-Fi без изменения таблицы. */
static DEFINE_MUTEX(lock268);
static unsigned int checked268;

static int compare268(struct miel_transport *bus, const struct miel_packet *tx,
		      struct miel_packet *rx)
{
	if (checked268 >= 2 || tx->start >> 24 != 18)
		return -EACCES;
	*rx = groups264[2 + checked268];
	if (memcmp(rx, tx, sizeof(*tx)))
		return -ESTALE;
	checked268++;
	return 0;
}

static int submit268(struct emimpu_region_t *r)
{
	struct miel_transport reader = { .exchange = compare268 };
	struct device_node *node;
	int rc;

	guard(mutex)(&lock268);
	if (bus264.failed)
		return -EUCLEAN;
	if (!bus264.locked)
		return miel_submit(&bounds, r, &bus264);
	if (received264 != 4 || checked268 || !r || r->rg_num != 18)
		return -EACCES;
	/* Драйвер ищет первый совместимый узел глобально, независимо от pdev. */
	node = of_find_compatible_node(NULL, NULL, "mediatek,wifi");
	rc = node == client267->dev.of_node && !of_property_read_bool(node, "reg") ?
		0 : -ENODEV;
	of_node_put(node);
	if (rc)
		return rc;
	rc = miel_submit(&bounds, r, &reader);
	if (rc || checked268 != 2) {
		bus264.failed = true;
		return rc ?: -EIO;
	}
	pr_info("MIEL19 V268 checked=2 stored=4 reg=absent\n");
	return 0;
}
