// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Последовательность выполняет тот же код run_prov391. */
static unsigned int scenario;
module_param(scenario, uint, 0000);

static int mock_prepare(void *ctx, struct prov_result *r)
{
	if (!of_machine_is_compatible("linux,dummy-virt") || scenario == 8) {
		prov_block(r, "board");
		return -ENODEV;
	}
	if (scenario == 9) {
		prov_block(r, "node");
		return -ENODEV;
	}
	return 0;
}

static void mock_finish(void *ctx)
{
}

static int mock_snapshot(void *ctx, u32 *req, u32 *en, u32 *stb)
{
	if (scenario == 6)
		return -EIO;
	if (scenario == 7) {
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

static int mock_scpsys(void *ctx)
{
	return scenario == 10 ? -13 : 0;
}

static void mock_bindings(void *ctx, struct prov_result *r)
{
	r->dev_vcn = 1;
	r->dev_wifi = 1;
	r->gate = 0x1fff;
	r->rst_ret = 0;
	r->vcn_bound = 1;
	r->wifi_bound = 1;
	r->reg_ok = 1;
	r->volt = 1800000;
	r->en = 0;
	switch (scenario) {
	case 1:
		r->vcn_bound = 0;
		r->reg_ok = 0;
		r->volt = 0;
		break;
	case 2:
		r->wifi_bound = 0;
		r->reg_ok = 0;
		r->volt = 0;
		break;
	case 3:
		r->reg_ok = 0;
		r->volt = 0;
		break;
	case 4:
		r->volt = 1700000;
		break;
	case 5:
		r->en = 1;
		break;
	}
}

static void capture391(struct prov_result *r)
{
	struct prov_hw hw = {
		.ctx = NULL, .prepare = mock_prepare, .finish = mock_finish,
		.snapshot = mock_snapshot, .scpsys_snapshot = mock_scpsys,
		.bindings = mock_bindings,
	};

	run_prov391(&hw, r);
}
