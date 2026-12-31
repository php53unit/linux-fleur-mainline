/* Только RAM. Слова чтения SA и EA отсчитываются от начала DRAM. */
struct snapshot316 {
	u32 sa, ea, apc0, apc1;
};

static bool matches316(const struct snapshot316 *s, const struct reserved_mem *pool)
{
	u64 start = 0x40000000ULL + ((u64)s->sa << 16);
	u64 end = 0x40000000ULL + ((u64)s->ea << 16) + 0xffff;

	return start == pool->base && end == pool->base + pool->size - 1 &&
	       (s->apc0 & 0xffffff) == 0xb6da28 && s->apc1 == 0xb6db6d;
}

static int check316(void)
{
	const struct snapshot316 echo = { 2, 2, 2, 2 }, zero = {};
	const struct reserved_mem *pools[] = { bounds.conn, bounds.wifi };
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(pools); i++) {
		const struct miel_packet *high = &groups264[2 * i];
		const struct miel_packet *low = high + 1;
		struct snapshot316 sample = {
			.sa = (low->start & 0xffffff) - 0x4000,
			.ea = (low->end & 0xffffff) - 0x4000,
			.apc0 = low->apc,
			.apc1 = high->apc,
		};

		if (matches316(&echo, pools[i]) || matches316(&zero, pools[i]) ||
		    !matches316(&sample, pools[i]))
			return -EINVAL;
		/* Вывод 16 прав не различает два состояния старшего бита. */
		sample.apc0 ^= BIT(31);
		if (!matches316(&sample, pools[i]))
			return -EINVAL;
		sample.apc0 ^= BIT(0);
		if (matches316(&sample, pools[i]))
			return -EINVAL;
		sample.apc0 ^= BIT(0);
		sample.ea++;
		if (matches316(&sample, pools[i]))
			return -EINVAL;
	}
	pr_info("MIEL19 V316 echo=reject zero=reject control=separate model=match lock=unknown\n");
	/* Без независимого подтверждения блокировки не завершаем настройку. */
	return -EIO;
}
