// SPDX-License-Identifier: GPL-2.0-only
static bool owns332(struct port58 *p)
{
	return true;
}

static bool drained332(struct port58 *p)
{
	return m.fault != LATE || !m.sent;
}

static void peer58(struct port58 *p, bool pm)
{
	static const u32 packets[][3] = {
		{ 0x1c58, 1, 1 }, { 0x1c5a, 1, 1 }, { 0x1c58, 0, 2 },
		{ 0x1c5a, 2, 2 }, { 0x1c60, 2, 2 }, { 0x1c60, 0, 2 },
		{ 0x1c5a, 0, 2 }, { 0x1c58, 0, 1 },
	};
	u32 *msg = m.box[0] + 13;
	int n = m.sent++;

	if (m.fault == NACK && n == 1)
		n = 7;
	if (!pm || n >= ARRAY_SIZE(packets) || msg[0] != 0x201 || msg[4] ||
	    memcmp(msg + 1, packets[n], sizeof(packets[n])) ||
	    m.set[0] != BIT(13) || mutex_is_locked(&wacs_lock)) {
		m.bad = true;
	} else {
		u16 *word = &m.reg[msg[1] / 2];

		*word = (*word & ~msg[3]) | msg[2];
		if (n == 0)
			m.reg[0x1c66 / 2] |= BIT(15);
		if (n == 4 && m.fault != EN_ONLY)
			m.stable_after = ktime_add_us(ktime_get(), 300);
		if (n == 7)
			m.reg[0x1c66 / 2] &= 0x3fff;
	}
	m.set[0] = 0;
	m.box[2][21] = m.fault == NACK && !n;
	m.clr = m.fault == LOST ? 0 : BIT(21);
}

static int allow332(struct start331 *path)
{
	return 0;
}

static int domain332(struct start331 *path, enum phase331 phase, bool on)
{
	if (m.sent != 5 || m.reg[0x1c66 / 2] != 0xc200)
		m.bad = true;
	m.at += on ? 1 : -1;
	return 0;
}

static int check332(struct session318 *s)
{
	static const struct {
		enum fault77 fault;
		int rc, sent;
	} cases[] = {
		{ OK, 0, 8 }, { NACK, -EREMOTEIO, 2 }, { EN_ONLY, -EIO, 8 },
		{ LOST, -EUCLEAN, 1 }, { LATE, -EUCLEAN, 1 },
		 { BAD_ID, -ENODEV, 0 }, { OLD_ACK, -EBUSY, 0 },
	};
	struct resource window = DEFINE_RES_MEM(0x10000000, SZ_4K);
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		struct adapter318 a = { .owner = lease318, .session = {
			.mem = s->mem, .expected = s->expected,
			.validate = s->validate, .step = 4 } };
		struct power332 r = {
			.path = { .axi = &window, .irq = 1, .dma_mask = U32_MAX,
				.resources = allow332, .proof = allow332, .ready = allow332 },
			.port = { .box = { m.box[0], NULL, m.box[2] },
				.set = { &m.set[0], &m.set[1] }, .clr = &m.clr,
				.owns = owns332, .drained = drained332 },
			.domain = domain332,
		};
		int rc;

		mutex_init(&a.session.guard);
		memset(&m, 0, sizeof(m));
		m.fault = cases[i].fault;
		m.clr = m.fault == OLD_ACK ? BIT(21) : 0;
		m.reg[0x1c5a / 2] = 1;
		m.reg[0x1c66 / 2] = 0x200;
		m.reg[0x1e8c / 2] = 0xc00;
		rc = run332(&a.session, &r);
		if (rc != cases[i].rc || (!rc && (m.at != 3 || stop331(&r.path))) ||
		    run332(&a.session, &r) != -EACCES || m.at || m.bad ||
		    m.sent != cases[i].sent || m.reads != m.acks ||
		    r.path.stop_error != ((m.fault == LATE || m.fault == LOST) ? -EUCLEAN : 0))
			return -EINVAL;
	}
	pr_info("MIEL19 V332 cases=7 on=5 off=3 fenced=2\n");
	return 0;
}
