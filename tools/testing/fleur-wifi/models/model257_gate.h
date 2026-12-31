/* SPDX-License-Identifier: GPL-2.0 */
#define MIEL_DOMAINS 16
struct miel_bounds {
	const struct reserved_mem *conn, *wifi;
};

static inline int miel_range(const struct miel_bounds *mem, unsigned int id,
			     u64 start, u64 end)
{
	const struct reserved_mem *pool;
	int ret = miel_emi_check(mem->conn, mem->wifi);

	if (ret)
		return ret;
	if (id != 27 && id != 18)
		return -EPERM;
	pool = id == 27 ? mem->conn : mem->wifi;
	/* Запрещаем частичные и чужие диапазоны до сдвига на 16 бит. */
	if (start != pool->base || end != pool->base + pool->size - 1)
		return -ERANGE;
	return 0;
}

/* Две группы по восемь доменов, по три бита на домен. Условие
 * блокировки применяется последним, когда старшая группа уже проверена. */
struct miel_packet {
	u32 start, end, apc;
};

struct miel_transport {
	int (*exchange)(struct miel_transport *bus, const struct miel_packet *sent,
			struct miel_packet *readback);
	bool failed, locked;
};

static inline int miel_submit(const struct miel_bounds *mem, const struct emimpu_region_t *r,
			      struct miel_transport *bus)
{
	int i, g, ret;
	struct miel_packet tx, rx;

	if (!r || !r->apc)
		return -EINVAL;
	ret = miel_range(mem, r->rg_num, r->start, r->end);
	if (ret)
		return ret;
	if (r->lock != (r->rg_num == 18))
		return -EPERM;
	for (i = 0; i < MIEL_DOMAINS; i++) {
		unsigned int expected = i == 0 || i == 2 ?
			MTK_EMIMPU_NO_PROTECTION : MTK_EMIMPU_FORBIDDEN;

		if (r->apc[i] != expected)
			return -EPERM;
	}

	/* Вне теста нет транспорта. Никогда не выдаём проверку за запись. */
	if (!bus || !bus->exchange)
		return -EOPNOTSUPP;
	if (bus->failed || bus->locked)
		return -EACCES;
	tx.start = (r->start >> 16) | (r->rg_num << 24);
	for (g = 1; g >= 0; g--) {
		tx.end = (r->end >> 16) | ((u32)g << 24);
		tx.apc = !g && r->lock ? BIT(31) : 0;
		for (i = 0; i < 8; i++)
			tx.apc |= r->apc[g * 8 + i] << (3 * i);
		rx = (struct miel_packet){};
		ret = bus->exchange(bus, &tx, &rx);
		if (ret || tx.start != rx.start || tx.end != rx.end || tx.apc != rx.apc) {
			/* После частичной записи нельзя угадать фактическое состояние. */
			bus->failed = true;
			return ret < 0 ? ret : -EIO;
		}
	}
	bus->locked = r->lock;
	return 0;
}
