// SPDX-License-Identifier: GPL-2.0-only
/* Только QEMU. Декодирование и проверку двух проходов выполняет модуль образа. */
static unsigned int scenario;
module_param(scenario, uint, 0000);
static unsigned int reads, drops;

static int take381(void *ctx, u64 *epoch)
{
	*epoch = 1;
	return 0;
}

static void drop381(void *ctx)
{
	drops++;
}

static int check381(void *ctx, u64 *epoch, u32 *access)
{
	*epoch = 1;
	*access = PF_MIEL_B | PF_MT6366 | PF_PMIC_READ | PF_SPM_READ | PF_INFRA_READ | PF_LIVE;
	return 0;
}

static int read381(void *ctx, enum pf_bank bank, u16 off, u32 *v)
{
	bool on = scenario == 1;

	reads++;
	*v = 0;
	if (bank == PF_PMIC) {
		if (off == 0x1c58)
			*v = on || scenario == 2;
		if (off == 0x1c66)
			*v = on ? 0xc000 : scenario == 2 ? 0x8000 : 0;
	} else if (bank == PF_SPM) {
		if (off == 0x16c && scenario == 5)
			return -EIO;
		if (off == 0x16c)
			*v = on || scenario == 2 || (scenario == 3 && reads > 14) ? 2 : 0;
		if (off == 0x170)
			*v = on ? 2 : 0;
		if (off == 0x304)
			*v = on ? 0xd : 0x12;
	} else if (!on) {
		if (off == 0xc8)
			*v = BIT(24);
		if (off == 0x220 || off == 0x228)
			*v = 0x16000;
		if (off == 0x250 || (off == 0x258 && scenario != 2))
			*v = 0x40000;
	}
	return 0;
}

static int capture381(struct pf_report_v2 *out, int *a, int *b)
{
	struct pf_owner ops = { .ctx = out, .acquire = take381, .release = drop381,
		.check = check381, .read = read381 };
	int rc;

	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	*a = scenario != 1;
	rc = miel_consys_preflight_v2(&ops, out);
	*b = scenario == 4 ? 0 : *a;
	return drops == 1 && (rc || reads == 28) ? rc : -EIO;
}
