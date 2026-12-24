// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_pulse393. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

static unsigned int state, preflight_calls, on_snaps, off_snaps;
static bool off_phase;

static int mock_prepare(void *ctx, struct pulse_result *r)
{
	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 1) {
		pulse_block(r, "board");
		return -ENODEV;
	}
	if (scenario == 2) {
		pulse_block(r, "slot");
		return -EPERM;
	}
	if (scenario == 3) {
		pulse_block(r, "mode");
		return -EPERM;
	}
	state = scenario == 5 ? 1 : 0;
	preflight_calls = on_snaps = off_snaps = 0;
	off_phase = false;
	return 0;
}

static void mock_finish(void *ctx)
{
	(void)ctx;
}

static int mock_snapshot(void *ctx, struct pulse_sample *s)
{
	(void)ctx;
	if (scenario == 4)
		return -EIO;
	if (scenario == 17 && state == 1) {
		on_snaps++;
		if (on_snaps >= 2)
			state = 0;
	}
	if (scenario == 20 && off_phase && state == 0) {
		off_snaps++;
		if (off_snaps >= 2)
			state = 1;
	}
	s->req = state == 1;
	s->en = state == 1;
	s->stb = state == 1;
	return 0;
}

static int mock_preflight(void *ctx, struct pf_report_v2 *pf)
{
	(void)ctx;
	memset(pf, 0, sizeof(*pf));
	pf->base.op_en = 1;
	pf->base.vosel = 12;
	pf->base.domain = PF_OFF;
	pf->base.vcn18 = PF_OFF;
	pf->base.ctl = 0x12;
	pf->base.ack = 0x50000;
	preflight_calls++;
	if (scenario == 7)
		return -EIO;
	switch (scenario) {
	case 8:
		pf->base.op_en = 0;
		break;
	case 9:
		pf->base.domain = PF_ON;
		pf->base.ctl = 0x0d;
		pf->base.sta = 1;
		pf->base.sta2 = 1;
		break;
	case 10:
		pf->base.protect = 0x4000;
		break;
	case 11:
		pf->base.ack = 0x46000;
		break;
	case 12:
		pf->base.ccif_gated = 1;
		break;
	case 21:
		if (preflight_calls > 1) {
			pf->base.domain = PF_ON;
			pf->base.ctl = 0x0d;
			pf->base.sta = 1;
			pf->base.sta2 = 1;
		}
		break;
	}
	if (state == 1) {
		pf->base.vcn18 = PF_ON;
		pf->base.request = 1;
		pf->base.en = 1;
		pf->base.stb = 1;
	}
	return 0;
}

static int mock_bindings(void *ctx)
{
	(void)ctx;
	return scenario == 6 ? -ENODEV : 0;
}

static int mock_reset_status(void *ctx)
{
	(void)ctx;
	return scenario == 13 ? 0 : 1;
}

static int mock_wmt_sizes(void *ctx, u32 *conn, u32 *wifi)
{
	(void)ctx;
	*conn = scenario == 14 ? 0x400000 : 0x500000;
	*wifi = 0x600000;
	return 0;
}

static int mock_switch(void *ctx, bool on)
{
	(void)ctx;
	if (on) {
		if (scenario == 15)
			return -EIO;
		if (scenario == 16) {
			state = 2;
			return 0;
		}
		state = 1;
		return 0;
	}
	off_phase = true;
	if (scenario == 18)
		return -EIO;
	if (scenario == 19)
		return 0;
	state = 0;
	return 0;
}

static void mock_settle(void *ctx)
{
	(void)ctx;
}

static void capture393(struct pulse_result *r)
{
	struct pulse_hw hw = {
		.ctx = NULL, .prepare = mock_prepare, .finish = mock_finish,
		.snapshot = mock_snapshot, .preflight = mock_preflight,
		.bindings = mock_bindings, .reset_status = mock_reset_status,
		.wmt_sizes = mock_wmt_sizes, .vcn_switch = mock_switch,
		.settle = mock_settle,
	};

	run_pulse393(&hw, r);
}
