// SPDX-License-Identifier: GPL-2.0-only
/* Проверяем цикл домена при удерживаемом VCN18. Записи в модель
 * разрешены только пока MCU удерживается в сбросе. */
static const struct step337 {
	enum sp_bank bank;
	u32 off, value;
} order337[] = {
#include "order337.inc"
};

struct cycle337 {
	struct sim333 hw;
	unsigned int index, drop, stall;
	u32 status;
	bool off_seen;
};

static u32 read337(struct sp_pair *p, enum sp_bank bank, u32 off)
{
	struct cycle337 *c = container_of(sim333_of(p), struct cycle337, hw);
	u32 val = read333(p, bank, off);

	if (c->stall && c->index == c->stall) {
		const struct step337 *step = &order337[c->index - 1];

		/* Запрос принят, но соответствующее подтверждение осталось старым. */
		if (bank == SP_SPM && off == c->status)
			return val ^ BIT(1);
		if (bank == SP_INFRA && !c->status &&
		    off == (step->value == BIT(18) ? SP_ACK1 : SP_ACK))
			return val ^ step->value;
	}
	return val;
}

static void write337(struct sp_pair *p, enum sp_bank bank, u32 off, u32 word)
{
	struct cycle337 *c = container_of(sim333_of(p), struct cycle337, hw);
	const struct step337 *step;

	if (c->index >= ARRAY_SIZE(order337)) {
		c->hw.bad = true;
		return;
	}
	step = &order337[c->index++];
	if (bank != step->bank || off != step->off || word != step->value)
		c->hw.bad = true;
	if (c->drop != c->index)
		write333(p, bank, off, word);
}

static int cycle337_test(unsigned int drop, unsigned int stall, u32 status, bool fresh)
{
	struct cycle337 c = {
		.hw = { .ctl = BIT(20) | SP_ON, .reset = 1,
			.pair = { .allowed = allowed333, .accepted = accepted333,
				.read = read337, .write = write337, .delay = delay333,
				.ctl = SP_ON } },
		.drop = drop, .stall = stall, .status = status,
	};
	struct sim334 v = { .fault = fresh ? GOOD334 : STALE334 };
	struct conn333 *conn = &v.boot.conn;
	struct start331 *path = &conn->power.path;
	struct sp_pair *p = &c.hw.pair;
	int rc;

	mutex_init(&p->lock);
	memset(&m, 0, sizeof(m));
	m.sent = 5;
	m.reg[0x1c66 / 2] = 0xc200;
	conn->sp = p;
	conn->clock_on = conn->domain_on = true;
	conn->reset = reset334;
	v.boot.attempted = true;
	v.boot.quiescent = quiet334;
	v.boot.live = live334;
	v.boot.boot_count = count334;
	rc = domain333(path, RELEASE331, false);
	if (!rc)
		rc = domain333(path, DOMAIN331, false);
	if (!rc)
		rc = domain333(path, CLOCK331, false);
	if (!rc) {
		guard(mutex)(&p->lock);
		if (state333(conn) || c.index != 10 || c.hw.reset ||
		    c.hw.ctl != (BIT(20) | SP_OFF) || c.hw.prot != SP_ALL ||
		    c.hw.gate != SP_CCIF || !sp_power_is(p, false))
			return -EINVAL;
		c.off_seen = true;
	}
	if (!rc)
		rc = domain333(path, CLOCK331, true);
	if (!rc)
		rc = domain333(path, DOMAIN331, true);
	if (c.hw.bad || m.sent != 5 || v.stops != 1)
		return -EINVAL;
	if (drop || stall) {
		/* Даже повторный вход после отказа не должен дать следующую запись. */
		if (!rc || !p->blocked || c.hw.reset || v.releases ||
		    domain333(path, CLOCK331, true) != -EUCLEAN ||
		    c.index != (drop ?: stall))
			return -EINVAL;
		return 0;
	}
	if (rc || !c.off_seen || c.index != ARRAY_SIZE(order337) ||
	    c.hw.ctl != (BIT(20) | SP_ON) || c.hw.prot || c.hw.gate ||
	    domain333(path, RELEASE331, true) || v.releases != 1)
		return -EINVAL;
	/* Один и тот же цикл SCPSYS не заменяет свидетельство запуска v334. */
	rc = ready334(path);
	return rc == (fresh ? 0 : -ETIMEDOUT) && v.samples == (fresh ? 2 : 0)
		? 0 : -EINVAL;
}

static int check337(void)
{
	unsigned int i;

	for (i = 1; i <= ARRAY_SIZE(order337); i++) {
		if (cycle337_test(i, 0, 0, false))
			return -EINVAL;
		if ((i <= 4 || i >= 17) && cycle337_test(0, i, 0, false))
			return -EINVAL;
		if ((i == 9 || i == 13) &&
		    (cycle337_test(0, i, SP_STA, false) ||
		     cycle337_test(0, i, SP_STA2, false)))
			return -EINVAL;
	}
	if (cycle337_test(0, 0, 0, true) || cycle337_test(0, 0, 0, false))
		return -EINVAL;
	pr_info("MIEL19 V337 cases=34 drop=20 protect=8 power=4 fresh=1 stale=blocked\n");
	return 0;
}
