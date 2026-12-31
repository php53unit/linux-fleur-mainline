/* Только RAM. Модель хранит флаг ATF отдельно от регистров EMI. */
static int check321(void)
{
	struct image318 observed = {};
	unsigned int test, i;
	int ret;

	for (test = 0; test < 3; test++) {
		struct adapter318 adapter = {};
		struct image318 initial = { .field = {
			{ 0, 0, 0xb6db6d, 0xb6db6d },
			{ 0, 0, 0xb6db6d, 0xb6db6d },
		} };
		struct miel_transport *bus;
		struct miel_packet reply = {};

		device318 = initial;
		reads318 = writes318 = 0;
		fault318 = test ? 7 + test : 0;
		bus = init318(&adapter, &bounds, &initial, lease318);
		if (!bus)
			return -EINVAL;
		for (i = 0; i < 4; i++) {
			ret = bus->exchange(bus, &groups264[i], &reply);
			if (ret)
				break;
		}
		if (ret != (test == 0 ? 0 : test == 1 ? -EIO : -ENODATA) ||
		    writes318 != 4 || reads318 != 128 || locked321 != (test != 1) ||
		    device318.field[1][2] != 0xb6da28 ||
		    !!(reply.apc & BIT(31)) != (test == 0))
			return -EINVAL;
		if (!test)
			observed = device318;
		else if (memcmp(&observed, &device318, sizeof(observed)))
			return -EINVAL;
	}
	pr_info("MIEL19 V321 snapshots=3 identical=1 apc_bits=24 confirmed=1 denied=2\n");
	return 0;
}
