// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_conn397. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

static u32 m_key, m_sta, m_sta2, m_ctl, m_req0, m_req1, m_ccif;
static u8 m_v18;
static int m_rst;
static bool m_active_cleared;

static int mock_prepare(void *ctx, struct conn_result *r)
{
	(void)ctx;
	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 1) {
		conn_block(r, "board");
		return -ENODEV;
	}
	if (scenario == 2) {
		conn_block(r, "slot");
		return -EPERM;
	}
	if (scenario == 3) {
		conn_block(r, "mode");
		return -EPERM;
	}
	m_key = 1;
	m_sta = m_sta2 = 0;
	m_ctl = 0x12;
	m_req0 = m_req1 = 0;
	m_ccif = 0;
	m_v18 = 0;
	m_rst = 1;
	m_active_cleared = false;
	switch (scenario) {
	case 4:
		m_key = 0;
		break;
	case 5:
		m_sta = m_sta2 = 2;
		break;
	case 6:
		m_ctl = 0x0d;
		break;
	case 7:
		m_req0 = 0x16000;
		m_req1 = 0x40000;
		break;
	case 8:
		m_rst = 0;
		break;
	case 9:
		m_v18 = 7;
		break;
	case 10:
		m_ccif = 1;
		break;
	}
	return 0;
}

static void mock_finish(void *ctx)
{
	(void)ctx;
}

static u32 mock_rd_spm(void *ctx, u16 off)
{
	(void)ctx;
	switch (off) {
	case 0x000:
		return m_key;
	case 0x16c:
		return m_sta;
	case 0x170:
		return m_sta2;
	case 0x304:
		return m_ctl;
	default:
		return 0;
	}
}

static void mock_wr_spm(void *ctx, u16 off, u32 value)
{
	u32 old_ctl;

	(void)ctx;
	if (off != 0x304)
		return;
	old_ctl = m_ctl;
	m_ctl = value & 0x1f;
	m_sta = (m_ctl & BIT(2)) ? 2 : 0;
	m_sta2 = (m_ctl & BIT(3)) ? 2 : 0;
	if (scenario == 14) {
		m_sta = 0;
		m_sta2 = 0;
	}
	if (scenario == 15) {
		m_sta2 = 0;
	}
	if (scenario == 16 && (m_ctl & 0x1f) == 0x1e)
		m_ccif = 1;
	if (scenario == 17 && (m_ctl & 0x1f) == 0x0d)
		m_ccif = 1;
	if (scenario == 18 && old_ctl != 0x12 &&
	    (m_ctl & 0x1f) == 0x12) {
		m_sta = 0;
		m_sta2 = 2;
	}
	(void)old_ctl;
}

static u32 mock_rd_infra(void *ctx, u16 off)
{
	bool active = (m_ctl & 0x1f) == 0x0d;
	u32 ack0, ack1;

	(void)ctx;
	if (active) {
		ack0 = (m_req0 & 0x16000) ? 0x16000 : 0;
		ack1 = (m_req1 & 0x40000) ? 0x40000 : 0;
		if (scenario == 20 && !m_req0 && !m_req1) {
			ack0 = 0;
			ack1 = 0x40000;
		}
	} else {
		ack0 = 0x10000 | (m_req0 ? 0x06000 : 0);
		ack1 = 0x40000;
	}
	switch (off) {
	case 0x220:
		return m_req0;
	case 0x228:
		return ack0;
	case 0x250:
		return m_req1;
	case 0x258:
		return ack1;
	case 0x0c8:
		return m_ccif ? BIT(24) : 0;
	default:
		return 0;
	}
}

static void mock_wr_infra(void *ctx, u16 off, u32 value)
{
	bool active = (m_ctl & 0x1f) == 0x0d;

	(void)ctx;
	switch (off) {
	case 0x2a0:
		if (!(scenario == 22 && m_active_cleared))
			m_req0 |= value & 0x16000;
		break;
	case 0x2a8:
		if (!(scenario == 22 && m_active_cleared))
			m_req1 |= value & 0x40000;
		break;
	case 0x2a4:
		if (!(scenario == 21 && active) &&
		    !(scenario == 23 && !active)) {
			m_req0 &= ~(value & 0x16000);
			if (active)
				m_active_cleared = true;
		}
		break;
	case 0x2ac:
		if (!(scenario == 21 && active) &&
		    !(scenario == 23 && !active)) {
			m_req1 &= ~(value & 0x40000);
			if (active)
				m_active_cleared = true;
		}
		break;
	}
}

static void mock_delay(void *ctx)
{
	(void)ctx;
}

static int mock_reset_status(void *ctx)
{
	(void)ctx;
	return m_rst;
}

static u32 mock_rd_mcu(void *ctx)
{
	(void)ctx;
	if (m_rst)
		return scenario == 24 ? 0xffffffff : 0;
	if (scenario == 26)
		return 0;
	if (scenario == 27)
		return 0xdeadfeed;
	return 0x1d1e;
}

static int mock_mcu_set(void *ctx, bool asserted)
{
	(void)ctx;
	if (!asserted) {
		if (scenario == 25)
			return -EIO;
		m_rst = 0;
		return 0;
	}
	if (scenario == 28)
		return -EIO;
	m_rst = 1;
	return 0;
}

static void mock_poll_delay(void *ctx)
{
	(void)ctx;
}

static int mock_bindings(void *ctx)
{
	(void)ctx;
	return scenario == 11 ? -ENODEV : 0;
}

static int mock_v18_snapshot(void *ctx, struct conn397_sample *s)
{
	(void)ctx;
	s->req = (m_v18 >> 2) & 1;
	s->en = (m_v18 >> 1) & 1;
	s->stb = m_v18 & 1;
	return 0;
}

static int mock_v18_switch(void *ctx, bool on)
{
	(void)ctx;
	if (on) {
		if (scenario == 12)
			return -EIO;
		if (scenario == 13)
			return 0;
		m_v18 = 7;
		return 0;
	}
	if (scenario == 19)
		return -EIO;
	m_v18 = 0;
	return 0;
}

static void mock_settle(void *ctx)
{
	(void)ctx;
}

static void capture397(struct conn_result *r)
{
	struct conn_hw hw = {
		.ctx = NULL, .prepare = mock_prepare, .finish = mock_finish,
		.rd_spm = mock_rd_spm, .wr_spm = mock_wr_spm,
		.rd_infra = mock_rd_infra, .wr_infra = mock_wr_infra,
		.delay = mock_delay, .reset_status = mock_reset_status,
		.bindings = mock_bindings, .v18_snapshot = mock_v18_snapshot,
		.v18_switch = mock_v18_switch, .settle = mock_settle,
		.rd_mcu = mock_rd_mcu, .mcu_set = mock_mcu_set,
		.poll_delay = mock_poll_delay,
	};

	run_conn397(&hw, r);
}
