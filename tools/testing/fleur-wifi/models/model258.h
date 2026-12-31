/* SPDX-License-Identifier: GPL-2.0 */
struct owner258 {
	struct mutex lock;
	struct miel_transport bus;
	struct words256 live;
	u64 epoch, issued;
	int (*wait_reply)(struct owner258 *);
	int packets, lose;
	bool ready, blocked, exclusive, empty;
};

static bool current258(struct owner258 *o)
{
	return READ_ONCE(o->exclusive) && o->issued && o->issued == READ_ONCE(o->epoch);
}

static int exchange258(struct miel_transport *bus, const struct miel_packet *tx,
		       struct miel_packet *rx)
{
	struct owner258 *o = container_of(bus, struct owner258, bus);
	unsigned int group = tx->end >> 24;

	int rc;

	if (!current258(o))
		return -ESTALE;
	if (group > 1 || tx->start >> 24 != 18 || o->live.apc[0] & BIT(31))
		return -EPERM;
	o->packets++;
	o->empty = false;
	o->live.sa = (tx->start & 0xffffff) - SZ_1G / SZ_64K;
	o->live.ea = (tx->end & 0xffffff) - SZ_1G / SZ_64K;
	o->live.apc[group] = tx->apc;
	/* Ответ может потеряться после изменения виртуального банка. */
	if (o->packets == o->lose)
		return -ETIMEDOUT;
	/* Право может истечь, пока клиент ждёт подтверждения группы. */
	if (o->wait_reply) {
		rc = o->wait_reply(o);
		if (rc)
			return rc;
	}
	if (!current258(o))
		return -ESTALE;
	*rx = *tx;
	return 0;
}

static int prepare258(struct owner258 *o, const struct miel_bounds *pools,
		      u64 base, u64 size, u64 epoch, bool axi)
{
	struct words256 expected, zero = {};
	unsigned int apc[MIEL_DOMAINS];
	struct emimpu_region_t r = {
		.rg_num = 18, .start = base, .apc = apc, .lock = true,
	};
	int i, rc;

	if (!mutex_trylock(&o->lock))
		return -EBUSY;
	rc = -EUCLEAN;
	if (o->blocked)
		goto out;
	rc = -ESTALE;
	if (!o->ready)
		o->issued = epoch;
	if (!current258(o) || epoch != o->issued ||
	    base != pools->wifi->base || size != pools->wifi->size ||
	    size != 6 * SZ_1M || check_add_overflow(base, size - 1, &r.end))
		goto stop;
	expected = policy256(base, size);
	expected.apc[0] |= BIT(31);
	if (!o->ready) {
		/* Только первая точка входа может готовить заведомо пустой банк. */
		rc = -EACCES;
		if (axi || !o->empty || memcmp(&o->live, &zero, sizeof(zero)))
			goto stop;
		for (i = 0; i < MIEL_DOMAINS; i++)
			apc[i] = i == 0 || i == 2 ? 0 : 5;
		rc = miel_submit(pools, &r, &o->bus);
		if (rc)
			goto stop;
	}
	if (!current258(o)) {
		rc = -ESTALE;
		goto stop;
	}
	/* Даже при сохранённом ready требуется полное совпадение состояния. */
	rc = -EUCLEAN;
	if (o->empty || !o->bus.locked || o->bus.failed ||
	    memcmp(&o->live, &expected, sizeof(expected)))
		goto stop;
	o->ready = true;
	rc = 0;
	goto out;
stop:
	o->ready = false;
	o->blocked = true;
out:
	mutex_unlock(&o->lock);
	return rc;
}

static int run258(void)
{
	const struct reserved_mem conn = { .base = 0xbf000000, .size = 5 * SZ_1M };
	const struct reserved_mem wifi = { .base = 0xbe000000, .size = 6 * SZ_1M };
	const struct miel_bounds pools = { &conn, &wifi };
	int i;

	for (i = 0; i < 12; i++) {
		struct owner258 o = {
			.epoch = 1, .exclusive = true, .empty = i != 10,
			.bus.exchange = exchange258, .lose = i == 7 ? 1 : i == 8 ? 2 : 0,
		};
		int first, second, retry;

		mutex_init(&o.lock);
		first = prepare258(&o, &pools, wifi.base, wifi.size, 1, i == 9);
		if (i == 1)
			o.live.sa++;
		if (i == 2)
			o.live.apc[1] ^= 1;
		if (i == 3)
			o.live.apc[0] ^= BIT(31);
		if (i == 4)
			o.exclusive = false;
		if (i == 11)
			mutex_lock(&o.lock);
		second = prepare258(&o, &pools, wifi.base, wifi.size - (i == 5),
				    i == 6 ? 2 : 1, true);
		if (i == 11)
			mutex_unlock(&o.lock);
		retry = prepare258(&o, &pools, wifi.base, wifi.size, 1, false);
		printk(KERN_INFO "V258_OWNER %d %d %d %d %d %d\n",
		       i, first, second, retry, o.packets, o.blocked);
	}
	return 0;
}
