// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_vcn390. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

struct mock390 {
	u32 key, sta, sta2, ctl;
	u32 prot0, prot1, ack0_base, ack1_base, cg;
	u32 raw[6];
};

static struct mock390 mock;

static int mock_prepare(void *ctx, struct vcn_result *r)
{
	struct mock390 *m = ctx;

	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 15) {
		vcn_block(r, "board");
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
	m->raw[2] = 0x0001;
	m->raw[4] = 0x0c00;
	m->raw[5] = 0x0018;
	switch (scenario) {
	case 1:
		m->raw[2] = 0;
		break;
	case 2:
		m->raw[3] = 2;
		break;
	case 3:
		m->raw[4] = 0;
		break;
	case 8:
		m->key = 0;
		break;
	case 9:
		m->sta |= BIT(1);
		break;
	case 10:
		m->ctl = 0x1a;
		break;
	case 11:
		m->prot0 = 0x4000;
		break;
	case 12:
		m->ack1_base = 0xf9f00004;
		break;
	case 13:
		m->cg |= BIT(24);
		break;
	}
	return 0;
}

static void mock_finish(void *ctx)
{
}

static u32 mock_rd_spm(void *ctx, u16 off)
{
	struct mock390 *m = ctx;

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

static u32 mock_rd_infra(void *ctx, u16 off)
{
	struct mock390 *m = ctx;

	switch (off) {
	case 0x220:
		return m->prot0;
	case 0x228:
		return m->ack0_base;
	case 0x250:
		return m->prot1;
	case 0x258:
		return m->ack1_base;
	case 0x0c8:
		return m->cg;
	default:
		return 0;
	}
}

static int mock_reset_status(void *ctx)
{
	return scenario == 7 ? 0 : 1;
}

static int mock_snapshot(void *ctx, u32 *req, u32 *en, u32 *stb)
{
	if (scenario == 14)
		return -EIO;
	if (scenario == 5) {
		*req = 1;
		*en = 1;
		*stb = 1;
	} else {
		*req = 0;
		*en = 0;
		*stb = 0;
	}
	return 0;
}

static int mock_wmt_sizes(void *ctx, u32 *conn, u32 *wifi)
{
	*conn = scenario == 6 ? 0x400000 : 0x500000;
	*wifi = 0x600000;
	return 0;
}

static int mock_read_vcn(void *ctx, u32 raw[6])
{
	struct mock390 *m = ctx;
	int i;

	if (scenario == 4)
		return -EIO;
	for (i = 0; i < 6; i++)
		raw[i] = m->raw[i];
	return 0;
}

static void capture390(struct vcn_result *r)
{
	struct vcn_hw hw = {
		.ctx = &mock, .prepare = mock_prepare, .finish = mock_finish,
		.rd_spm = mock_rd_spm, .rd_infra = mock_rd_infra,
		.reset_status = mock_reset_status, .snapshot = mock_snapshot,
		.wmt_sizes = mock_wmt_sizes, .read_vcn = mock_read_vcn,
	};

	run_vcn390(&hw, r);
}
