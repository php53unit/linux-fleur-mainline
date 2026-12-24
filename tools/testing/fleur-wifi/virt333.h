// SPDX-License-Identifier: GPL-2.0-only
enum fault333 { GOOD333, DENY333, OLD333, GATE333, STA333, ACK333, OFF333 };
struct sim333 {
	struct sp_pair pair;
	enum fault333 fault;
	u32 ctl, prot, gate;
	int writes, reset;
	bool bad;
};

#define sim333_of(p) container_of(p, struct sim333, pair)

static int allowed333(struct sp_pair *p)
{
	return sim333_of(p)->fault == DENY333;
}

static bool accepted333(struct sp_pair *p, u32 bit, bool on)
{
	return sim333_of(p)->fault != ACK333;
}

static void delay333(struct sp_pair *p)
{
}

static u32 read333(struct sp_pair *p, enum sp_bank bank, u32 off)
{
	struct sim333 *v = sim333_of(p);

	lockdep_assert_held(&p->lock);
	if (bank == SP_SPM) {
		switch (off) {
		case SP_CONFIG: return 1;
		case SP_CTL: return v->ctl;
		case SP_STA2:
			if (v->fault == STA333)
				return 0;
			fallthrough;
		case SP_STA: return (v->ctl & 12) == 12 ? BIT(1) : 0;
		}
	} else {
		switch (off) {
		case SP_CG_STA: return v->gate;
		case SP_ACK: case SP_PROT: return v->prot & SP_CHANNELS;
		case SP_ACK1: case SP_PROT1: return v->prot & BIT(18);
		}
	}
	v->bad = true;
	return U32_MAX;
}

static void write333(struct sp_pair *p, enum sp_bank bank, u32 off, u32 word)
{
	struct sim333 *v = sim333_of(p);

	lockdep_assert_held(&p->lock);
	v->writes++;
	if (m.sent != 5 || m.reg[0x1c66 / 2] != 0xc200 || v->reset)
		v->bad = true;
	if (bank == SP_SPM) {
		if (off != SP_CTL || v->gate || v->prot != SP_ALL ||
		    (word & ~0x1f) != BIT(20))
			v->bad = true;
		v->ctl = word;
		return;
	}
	if (off == SP_CG_SET || off == SP_CG_CLR) {
		if (word != SP_CCIF || (v->ctl & 31) != SP_OFF || v->prot != SP_ALL)
			v->bad = true;
		if (v->fault != GATE333)
			v->gate = off == SP_CG_SET ? word : 0;
		return;
	}
	if (v->gate || (v->ctl & 31) != SP_ON ||
	    !is_power_of_2(word) || !(word & SP_ALL) ||
	    ((off == SP_SET1 || off == SP_CLR1) != (word == BIT(18))))
		v->bad = true;
	if (off == SP_SET1 || off == SP_SET) {
		if (v->fault != OFF333)
			v->prot |= word;
	} else if (off == SP_CLR1 || off == SP_CLR) {
		v->prot &= ~word;
	} else {
		v->bad = true;
	}
}

static int reset333(struct start331 *path, bool on)
{
	struct sim333 *v = sim333_of(conn333_of(path)->sp);

	if (v->gate || v->prot || (v->ctl & 31) != SP_ON || v->reset == on)
		v->bad = true;
	v->reset = on;
	return 0;
}

static int check333(struct session318 *s)
{
	static const int errors[] = { 0, -EACCES, -ESTALE, -EUCLEAN,
				      -ETIMEDOUT, -ETIMEDOUT, 0 };
	struct resource window = DEFINE_RES_MEM(0x10000000, SZ_4K);
	int i;

	for (i = 0; i < ARRAY_SIZE(errors); i++) {
		struct adapter318 a = { .owner = lease318, .session = {
			.mem = s->mem, .expected = s->expected,
			.validate = s->validate, .step = 4 } };
		struct sim333 v = {
			.fault = i, .ctl = SP_OFF | BIT(20), .gate = SP_CCIF,
			.prot = i == OLD333 ? 0 : SP_ALL,
			.pair = { .allowed = allowed333, .accepted = accepted333,
				.read = read333, .write = write333, .delay = delay333,
				.ctl = SP_OFF, .prot = SP_ALL, .gated = true },
		};
		struct conn333 c = {
			.sp = &v.pair, .resources = allow332, .reset = reset333,
			.power = {
				.path = { .axi = &window, .irq = 1, .dma_mask = U32_MAX,
					.proof = allow332, .ready = allow332 },
				.port = { .box = { m.box[0], NULL, m.box[2] },
					.set = { &m.set[0], &m.set[1] }, .clr = &m.clr,
					.owns = owns332, .drained = drained332 },
			},
		};
		struct start331 *path = &c.power.path;
		int rc;

		mutex_init(&a.session.guard);
		mutex_init(&v.pair.lock);
		memset(&m, 0, sizeof(m));
		m.reg[0x1c5a / 2] = 1;
		m.reg[0x1c66 / 2] = 0x200;
		m.reg[0x1e8c / 2] = 0xc00;
		rc = run333(&a.session, &c);
		if (rc != errors[i])
			return -EINVAL;
		if (!rc) {
			if (!v.reset || m.sent != 5)
				return -EINVAL;
			mutex_lock(&a.session.guard);
			rc = stop331(path);
			mutex_unlock(&a.session.guard);
			if (!!rc != (i == OFF333))
				return -EINVAL;
		}
		if (v.bad || m.bad || v.reset || m.acks != m.reads)
			return -EINVAL;
		if (i == GOOD333) {
			if (m.sent != 8 || v.writes != 20 || v.gate != SP_CCIF ||
			    v.ctl != (SP_OFF | BIT(20)) || v.prot != SP_ALL)
				return -EINVAL;
		} else if (i <= OLD333) {
			if (m.sent || v.writes)
				return -EINVAL;
		} else if (!v.pair.blocked || !path->stop_error || m.sent != 5) {
			return -EINVAL;
		}
	}
	pr_info("MIEL19 V333 cases=7 cycle=1 refused=2 held=4\n");
	return 0;
}
