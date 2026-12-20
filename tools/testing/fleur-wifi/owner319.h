/* Только модель. Значения полей владельца не извлекаются из прав APC. */
struct owner319 {
	struct adapter318 adapter;
	bool conn, wifi, idle, gps_safe, initial_known;
	unsigned int lose_at, epoch;
	int lock18;
};

static int validate319(struct adapter318 *a, unsigned int step)
{
	struct owner319 *o = container_of(a, struct owner319, adapter);

	/* Последнее чтение перед выбранным SET завершилось в другом поколении. */
	if (reads318 == o->lose_at)
		o->epoch++;
	if (o->epoch != 1)
		return -ESTALE;
	if (!o->conn || !o->wifi || !o->idle || !o->gps_safe || !o->initial_known)
		return -EACCES;
	if (step == 4 && o->lock18 != 1)
		return -ENODATA;
	return 0;
}

static int check319(void)
{
	struct image318 initial = { .field = {
		{ 0, 0, 0xb6db6d, 0xb6db6d },
		{ 0, 0, 0xb6db6d, 0xb6db6d },
	} };
	unsigned int test, i, count, reads;
	struct miel_packet rx;
	int ret, error;

	for (test = 0; test < 15; test++) {
		struct owner319 o = {
			.conn = true, .wifi = true, .idle = true, .gps_safe = true,
			.initial_known = true, .epoch = 1, .lose_at = UINT_MAX, .lock18 = 1,
		};
		struct miel_transport *bus;

		reads318 = writes318 = fault318 = 0;
		device318 = initial;
		count = 0;
		if (test < 4) {
			count = test;
			o.lose_at = 32 * test + 16;
			error = -ESTALE;
		} else if (test < 8) {
			/* Меняем по одному полю каждого региона до первого SET. */
			device318.field[(test - 4) / 2][test % 2 ? 2 : 0] ^= 1;
			error = -EIO;
		} else if (test < 13) {
			o.conn = test != 8;
			o.wifi = test != 9;
			o.idle = test != 10;
			o.gps_safe = test != 11;
			o.initial_known = test != 12;
			error = -EACCES;
		} else {
			/* Слово APC совпало, независимый источник не подтвердил lock. */
			o.lock18 = test == 13 ? 0 : -1;
			count = 4;
			error = -ENODATA;
		}
		bus = init318(&o.adapter, &bounds, &initial, validate319);
		if (!bus)
			return -EINVAL;
		for (i = 0; i < 4; i++) {
			ret = bus->exchange(bus, &groups264[i], &rx);
			if (ret)
				break;
		}
		if (ret != error || writes318 != count || !o.adapter.session.failed ||
		    (error == -EACCES && reads318))
			return -EINVAL;
		reads = reads318;
		if (bus->exchange(bus, &groups264[0], &rx) != -EACCES ||
		    reads != reads318 || writes318 != count)
			return -EINVAL;
	}
	pr_info("MIEL19 V319 changed=4 initial=4 missing=5 lock=2 replay=blocked\n");
	return 0;
}
