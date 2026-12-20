// SPDX-License-Identifier: GPL-2.0-only
/* Только virt. Регион GPS не программируем и не добавляем в список SMC. */
struct evidence320 {
	struct adapter318 adapter;
	unsigned int test;
	bool independent, locked;
	u32 epoch, region, after_set;
};

static int validate320(struct adapter318 *a, unsigned int step)
{
	struct evidence320 *o = container_of(a, struct evidence320, adapter);
	unsigned int test = o->test;
	u32 gps = test == 2 ? 0xb6db6d : 0xb6da28;
	u32 before = a->session.expected.field[0][2] & 0xffffff;

	/* В сценарии 0 активность неизвестна, в 1 GPS подтверждённо выключен.
	 * Для активного GPS сравниваем и промежуточные, и конечные права. */
	if (!test)
		return -ENODATA;
	if (test != 1 && (before != gps || gps != 0xb6da28 ||
			  a->session.expected.field[0][3] != 0xb6db6d))
		return -EACCES;
	if (step != 4)
		return 0;
	/* Синтетическая независимая квитанция. В реальном READ этих полей нет. */
	if (!o->independent)
		return -ENODATA;
	if (o->epoch != 1 || o->after_set != step)
		return -ESTALE;
	if (o->region != 18)
		return -EPERM;
	if (!o->locked)
		return -EIO;
	return 0;
}

static int check320(void)
{
	static const int errors[] = { -ENODATA, 0, -EACCES, -EACCES, -EACCES,
				      -ENODATA, -ESTALE, -EPERM, -EIO, 0 };
	u64 first = bounds.conn->base + 4 * SZ_1M;
	u64 last = first + 0xfffff - 1;
	unsigned int page, d, conflicts = 0, test, i;
	struct miel_packet rx;
	int ret;

	if (last + 2 != bounds.conn->base + bounds.conn->size ||
	    (last >> 16) - (first >> 16) + 1 != 16)
		return -EINVAL;
	for (page = 0; page < 16; page++) {
		for (d = 0; d < 16; d++) {
			/* После первой группы 27 младшие права ещё исходные. */
			u32 low = (0xb6db6dU >> (3 * (d % 8))) & 7;
			u32 high = (groups264[d < 8 ? 1 : 0].apc >> (3 * (d % 8))) & 7;
			u32 deny = low == 5 || high == 5 ? 5 : 0;

			if ((first >> 16) + page > (last >> 16) ||
			    high != (d == 0 || d == 2 ? 0 : 5))
				return -EINVAL;
			if (low != high) {
				if (deny != low || high != 0)
					return -EINVAL;
				conflicts++;
			}
		}
	}
	if (conflicts != 32)
		return -EINVAL;
	for (test = 0; test < ARRAY_SIZE(errors); test++) {
		struct evidence320 o = {
			.test = test, .independent = test != 5, .locked = test != 8,
			.epoch = 1, .region = test == 7 ? 27 : 18,
			.after_set = test == 6 ? 3 : 4,
		};
		struct miel_transport *bus;
		struct image318 initial = { .field = {
			{ 0, 0, 0xb6da28, 0xb6db6d },
			{ 0, 0, 0xb6db6d, 0xb6db6d },
		} };

		initial.field[0][0] = (bounds.conn->base - 0x40000000) >> 16;
		initial.field[0][1] = (last + 1 - 0x40000000) >> 16;
		if (test == 3)
			initial.field[0][2] = 0xb6db6d;
		if (test == 4)
			initial.field[0][3] ^= 1;
		device318 = initial;
		reads318 = writes318 = fault318 = 0;
		bus = init318(&o.adapter, &bounds, &initial, validate320);
		if (!bus)
			return -EINVAL;
		for (i = 0; i < 4; i++) {
			ret = bus->exchange(bus, &groups264[i], &rx);
			if (ret)
				break;
		}
		if (ret != errors[test] || writes318 != (test == 1 || test >= 5 ? 4 : 0))
			return -EINVAL;
	}
	pr_info("MIEL19 V320 pages=16 conflicts=32 priorities=3 gps=5 lock=5\n");
	return 0;
}
