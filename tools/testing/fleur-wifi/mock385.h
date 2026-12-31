// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_conn385. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

struct mock385 {
	u32 key, sta, sta2, ctl;
	u32 prot0, prot1, ack0_base, ack1_base, cg;
};

static struct mock385 mock;

static bool mock385_on(const struct mock385 *m)
{
	return (m->sta & BIT(1)) && (m->sta2 & BIT(1));
}

static int mock_prepare(void *ctx, struct conn_result *r)
{
	struct mock385 *m = ctx;

	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 14) {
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
	if (scenario == 9)
		m->ctl = 0x1a;
	if (scenario == 10)
		m->prot0 = 0x4000;
	if (scenario == 12)
		m->key = 0;
	if (scenario == 13)
		m->cg |= BIT(24);
	if (scenario == 15)
		m->sta |= BIT(1);
	return 0;
}

static void mock_finish(void *ctx)
{
}

static u32 mock_rd_spm(void *ctx, u16 off)
{
	struct mock385 *m = ctx;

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
	struct mock385 *m = ctx;

	if (off != 0x304)
		return;
	m->ctl = value;
	switch (scenario) {
	case 3:
		/* Оба статуса не поднимаются. */
		m->sta &= ~BIT(1);
		m->sta2 &= ~BIT(1);
		break;
	case 4:
		/* Второй статус не поднимается. */
		m->sta = (m->sta & ~BIT(1)) | ((value & BIT(2)) ? BIT(1) : 0);
		m->sta2 &= ~BIT(1);
		break;
	case 5:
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
	struct mock385 *m = ctx;
	bool on = mock385_on(m);
	u32 a0, a1;

	if (on) {
		if (scenario == 1) {
			a0 = m->ack0_base | (m->prot0 & CONN384_PROT0);
			a1 = m->ack1_base | (m->prot1 & CONN384_PROT1);
		} else if (scenario == 7) {
			a0 = 0;
			a1 = 0;
		} else {
			a0 = m->prot0 & CONN384_PROT0;
			a1 = m->prot1 & CONN384_PROT1;
		}
	} else {
		a0 = m->ack0_base | (scenario == 2 ? 0 : (m->prot0 & CONN384_PROT0));
		a1 = m->ack1_base | (scenario == 2 ? 0 : (m->prot1 & CONN384_PROT1));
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
	struct mock385 *m = ctx;

	if (scenario == 6 && mock385_on(m) && (off == 0x2a4 || off == 0x2ac))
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
}

static void mock_delay(void *ctx)
{
}

static int mock_reset_status(void *ctx)
{
	return scenario == 11 ? 0 : 1;
}

static int mock_v18_off(void *ctx)
{
	return scenario == 8 ? 0 : 1;
}

static void capture385(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = &mock, .prepare = mock_prepare, .finish = mock_finish,
		.rd_spm = mock_rd_spm, .wr_spm = mock_wr_spm,
		.rd_infra = mock_rd_infra, .wr_infra = mock_wr_infra,
		.delay = mock_delay, .reset_status = mock_reset_status,
		.v18_off = mock_v18_off,
	};

	run_conn385(&hw, r);
}
