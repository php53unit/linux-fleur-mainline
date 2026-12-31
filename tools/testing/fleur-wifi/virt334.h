// SPDX-License-Identifier: GPL-2.0-only
enum fault334 {
	GOOD334, NO_STATUS334, NO_EVENT334, STALE334, DOUBLE334, RACE334,
	DEAD334, LOST334, STUCK334, PARTIAL334, DMA334, ASSERT334,
};

struct sim334 {
	struct boot334 boot;
	enum fault334 fault;
	int samples, polls, releases, stops;
};

#define sim334_of(b) container_of(b, struct sim334, boot)

static int status334(struct boot334 *b)
{
	if (sim334_of(b)->fault == NO_STATUS334)
		return -EOPNOTSUPP;
	return !sim333_of(b->conn.sp)->reset;
}

static int set334(struct boot334 *b, bool asserted)
{
	struct sim334 *v = sim334_of(b);

	if (asserted) {
		v->stops++;
		if (v->fault == ASSERT334)
			return 0;
	} else {
		v->releases++;
	}
	reset333(&b->conn.power.path, !asserted);
	return !asserted && v->fault == PARTIAL334 ? -EIO : 0;
}

static int count334(struct boot334 *b, u64 *count)
{
	struct sim334 *v = sim334_of(b);

	*count = 7;
	if (!v->releases || v->fault == STALE334)
		return 0;
	if (v->fault == GOOD334 && !v->polls++)
		return 0;
	*count = v->fault == DOUBLE334 || (v->fault == RACE334 && v->samples) ? 9 : 8;
	return 0;
}

static int live334(struct boot334 *b)
{
	return sim334_of(b)->fault == LOST334 ? -ENOLINK : 0;
}

static int quiet334(struct boot334 *b)
{
	return sim334_of(b)->fault == DMA334 ? -EBUSY : 0;
}

static u32 sample334(struct boot334 *b)
{
	struct sim334 *v = sim334_of(b);
	struct sim333 *sp = sim333_of(b->conn.sp);

	if (!sp->reset || sp->gate || sp->prot || live334(b))
		sp->bad = true;
	v->samples++;
	if (v->fault == DEAD334)
		return 0xdeadfeed;
	if (v->fault == STUCK334 || (v->fault == GOOD334 && v->samples == 1))
		return 0;
	return 0x1d1e;
}

static int check334(struct session318 *s)
{
	static const int errors[] = { 0, -EOPNOTSUPP, -ENODEV, -ETIMEDOUT,
		-ESTALE, -ESTALE, -EIO, -ENOLINK, -ETIMEDOUT, -EIO, 0, 0 };
	static const int samples[] = { 2, 0, 0, 0, 0, 1, 1, 0, 42, 0, 1, 1 };
	struct resource window = DEFINE_RES_MEM(0x10000000, SZ_4K);
	struct resource mcu = DEFINE_RES_MEM(0x18002000, SZ_4K);
	int i;

	for (i = 0; i < ARRAY_SIZE(errors); i++) {
		struct adapter318 a = { .owner = lease318, .session = {
			.mem = s->mem, .expected = s->expected,
			.validate = s->validate, .step = 4 } };
		struct sim333 sp = {
			.ctl = SP_OFF | BIT(20), .gate = SP_CCIF, .prot = SP_ALL,
			.pair = { .allowed = allowed333, .accepted = accepted333,
				.read = read333, .write = write333, .delay = delay333,
				.ctl = SP_OFF, .prot = SP_ALL, .gated = true },
		};
		struct sim334 v = { .fault = i };
		struct boot334 *b = &v.boot;
		struct start331 *path = &b->conn.power.path;
		bool early = i == NO_STATUS334 || i == NO_EVENT334;
		bool held = i == DMA334 || i == ASSERT334;
		int rc;

		mutex_init(&a.session.guard);
		mutex_init(&sp.pair.lock);
		memset(&m, 0, sizeof(m));
		m.reg[0x1c5a / 2] = 1;
		m.reg[0x1c66 / 2] = 0x200;
		m.reg[0x1e8c / 2] = 0xc00;
		b->conn.sp = &sp.pair;
		b->conn.power.port = (struct port58) {
			.box = { m.box[0], NULL, m.box[2] },
			.set = { &m.set[0], &m.set[1] }, .clr = &m.clr,
			.owns = owns332, .drained = drained332,
		};
		*path = (struct start331) { .axi = &window, .irq = 1,
			.dma_mask = U32_MAX, .proof = allow332 };
		/* Маркеры валидны только для гостевых функций без доступа к MMIO. */
		b->rst = (struct reset_control *)&sp;
		b->base = (void __iomem *)&sp;
		b->window = &mcu;
		b->resources = allow332;
		b->boot_count = i == NO_EVENT334 ? NULL : count334;
		b->live = live334;
		b->quiescent = quiet334;
		rc = run334(&a.session, b);
		if (rc != errors[i] || v.samples != samples[i])
			return -EINVAL;
		if (!rc) {
			if (!sp.reset || m.sent != 5)
				return -EINVAL;
			mutex_lock(&a.session.guard);
			rc = stop331(path);
			mutex_unlock(&a.session.guard);
			if (rc != (i == DMA334 ? -EBUSY : i == ASSERT334 ? -ESTALE : 0))
				return -EINVAL;
		}
		if (sp.bad || m.bad || sp.reset != held || !!path->stop_error != held ||
		    v.releases != !early || v.stops != (!early && i != DMA334) ||
		    m.sent != (early ? 0 : held ? 5 : 8) ||
		    sp.writes != (early ? 0 : held ? 10 : 20))
			return -EINVAL;
	}
	pr_info("MIEL19 V334 cases=12 fresh=1 stale=blocked held=2\n");
	return 0;
}
