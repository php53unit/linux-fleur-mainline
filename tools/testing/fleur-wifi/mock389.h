// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_conn389. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

struct mock389 {
	u32 key, sta, sta2, ctl;
	u32 prot0, prot1, ack0_base, ack1_base, cg;
	bool reprot_bad, v18bad;
};

static struct mock389 mock;

static bool mock389_on(const struct mock389 *m)
{
	return (m->sta & BIT(1)) && (m->sta2 & BIT(1));
}

static bool mock389_forced(const struct mock389 *m)
{
	if (!mock389_on(m))
		return true;
	switch (scenario) {
	case 1:
		return !(m->ctl & BIT(0));
	case 2:
		return !!(m->ctl & BIT(4));
	case 3:
		return (m->ctl & BIT(4)) || (m->ctl & BIT(1));
	case 4:
		return true;
	case 5:
		return false;
	default:
		return true;
	}
}

static int mock_prepare(void *ctx, struct conn_result *r)
{
	struct mock389 *m = ctx;

	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 20) {
		conn_block(r, "board");
		return -ENODEV;
	}
	memset(m, 0, sizeof(*m));
	m->key = 1;
	m->sta = 0x00201e01;
	m->sta2 = 0x00201e00;
	m->ctl = 0x12;
	m->ack0_base = 0x301f1000;
	m->ack1_base = 0xf9f40004;
	m->cg = 0x180;
	switch (scenario) {
	case 15:
		m->ctl = 0x1a;
		break;
	case 16:
		m->prot0 = 0x4000;
		break;
	case 18:
		m->key = 0;
		break;
	case 19:
		m->cg |= BIT(24);
		break;
	case 21:
		m->sta |= BIT(1);
		break;
	}
	return 0;
}

static void mock_finish(void *ctx)
{
}

static u32 mock_rd_spm(void *ctx, u16 off)
{
	struct mock389 *m = ctx;

	switch (off) {
	case 0x000:
		return m->key;
	case 0x16c:
		return m->sta;
	case 0x170:
		return m->sta2;
	case 0x304:
		return m->ctl;
	default:
		return 0;
	}
}

static void mock_wr_spm(void *ctx, u16 off, u32 value)
{
	struct mock389 *m = ctx;

	if (off != 0x304)
		return;
	m->ctl = value;
	switch (scenario) {
	case 7:
		/* Оба статуса не поднимаются. */
		m->sta &= ~BIT(1);
		m->sta2 &= ~BIT(1);
		break;
	case 8:
		/* Второй статус не поднимается. */
		m->sta = (m->sta & ~BIT(1)) | ((value & BIT(2)) ? BIT(1) : 0);
		m->sta2 &= ~BIT(1);
		break;
	case 9:
		/* Статусы остаются единичными после первого подъёма. */
		if (value & BIT(2))
			m->sta |= BIT(1);
		if (value & BIT(3))
			m->sta2 |= BIT(1);
		break;
	default:
		m->sta = (m->sta & ~BIT(1)) | ((value & BIT(2)) ? BIT(1) : 0);
		m->sta2 = (m->sta2 & ~BIT(1)) | ((value & BIT(3)) ? BIT(1) : 0);
	}
}

static u32 mock_rd_infra(void *ctx, u16 off)
{
	struct mock389 *m = ctx;
	bool on = mock389_on(m);
	u32 a0, a1;

	if (on) {
		if (scenario == 0 && (m->ctl & 0x1f) == 0x0c) {
			/* На шаге без изоляции бит 16 не подтверждается. */
			a0 = m->prot0 & 0x6000;
			a1 = m->ack1_base | (m->prot1 & CONN389_PROT1);
		} else if (scenario == 0 && (m->ctl & 0x1f) == 0x0d) {
			/* После снятия сброса ACK следует за запросами. */
			a0 = m->prot0 & CONN389_PROT0;
			a1 = m->prot1 & CONN389_PROT1;
		} else if (scenario == 23 && (m->ctl & 0x1f) == 0x0d) {
			/* На активном шаге защита не подтверждается. */
			a0 = 0;
			a1 = 0;
		} else if (scenario == 12 && m->reprot_bad) {
			a0 = m->ack0_base;
			a1 = m->ack1_base;
		} else if (mock389_forced(m)) {
			a0 = m->ack0_base | (m->prot0 & CONN389_PROT0);
			a1 = m->ack1_base | (m->prot1 & CONN389_PROT1);
		} else {
			a0 = m->prot0 & CONN389_PROT0;
			a1 = m->prot1 & CONN389_PROT1;
		}
	} else if (scenario == 6) {
		a0 = m->ack0_base;
		a1 = m->ack1_base;
	} else {
		a0 = m->ack0_base | (m->prot0 & CONN389_PROT0);
		a1 = m->ack1_base | (m->prot1 & CONN389_PROT1);
	}
	switch (off) {
	case 0x220:
		return m->prot0;
	case 0x228:
		return a0;
	case 0x250:
		return m->prot1;
	case 0x258:
		return a1;
	case 0x0c8:
		return m->cg;
	default:
		return 0;
	}
}

static void mock_wr_infra(void *ctx, u16 off, u32 value)
{
	struct mock389 *m = ctx;
	bool on = mock389_on(m);

	if (scenario == 10 && on && (m->ctl & 0x1f) == 0x0e &&
	    (off == 0x2a4 || off == 0x2ac))
		return;
	if (scenario == 22 && on && (m->ctl & 0x1f) == 0x1e &&
	    (off == 0x2a4 || off == 0x2ac))
		return;
	switch (off) {
	case 0x2a0:
		m->prot0 |= value;
		break;
	case 0x2a4:
		m->prot0 &= ~value;
		break;
	case 0x2a8:
		m->prot1 |= value;
		break;
	case 0x2ac:
		m->prot1 &= ~value;
		break;
	}
	if (off == 0x2a4 || off == 0x2ac) {
		if (on && scenario == 11 && (m->ctl & 0x1f) == 0x0e) {
			/* На втором шаге пропадают статусы питания. */
			m->sta &= ~BIT(1);
			m->sta2 &= ~BIT(1);
		}
		if (on && scenario == 12 && (m->ctl & 0x1f) == 0x0e)
			/* После первой очистки ACK больше не подтверждается. */
			m->reprot_bad = true;
		if (on && scenario == 13)
			m->v18bad = true;
	}
}

static void mock_delay(void *ctx)
{
}

static int mock_reset_status(void *ctx)
{
	return scenario == 17 ? 0 : 1;
}

static int mock_v18_off(void *ctx)
{
	struct mock389 *m = ctx;

	return scenario == 14 || m->v18bad ? 0 : 1;
}

static void capture389(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = &mock, .prepare = mock_prepare, .finish = mock_finish,
		.rd_spm = mock_rd_spm, .wr_spm = mock_wr_spm,
		.rd_infra = mock_rd_infra, .wr_infra = mock_wr_infra,
		.delay = mock_delay, .reset_status = mock_reset_status,
		.v18_off = mock_v18_off,
	};

	run_conn389(&hw, r);
}
