// SPDX-License-Identifier: GPL-2.0-only
/* У модели собственное состояние, независимое от ожидаемого снимка. */
static u32 regs408[4][4] = { [3][1] = 0x3ffff };
static bool sealed408;
static struct miel_packet last408;

static unsigned long read408(unsigned int r, unsigned int i)
{
	if (fault407 == 1 && !r && i == 1 && !attempts408)
		return 1;
	if (fault407 == 3 && groups407 == 4 && r == 1 && i == 3)
		return 0;
	if (fault407 == 4 && r == 2 && i == 0)
		return 1;
	if (fault407 == 5 && r == 3)
		return 0;
	if (fault407 == 6 && attempts408 == 2 && !r && i == 2)
		return 0;
	if (fault407 == 9 && attempts408 == 5 && r == 1 && i == 2)
		return 0;
	if (fault407 == 10 && r == 1 && i == 0 && !attempts408)
		return 1;
	return regs408[r][i];
}

static unsigned long set408(const struct miel_packet *p)
{
	unsigned int id = p->start >> 24, g = p->end >> 24, r = id == 18;

	if ((id != 27 && id != 18) || g > 1)
		return -3UL;
	if (fault407 == 7 && attempts408 == 3)
		return 0x200c;
	if (r && sealed408) {
		if (memcmp(&last408, p, sizeof(*p)) || fault407 == 8)
			return -3UL;
		return -4UL;
	}
	if (r && !g && (p->apc & BIT(31))) {
		last408 = *p;
		sealed408 = fault407 != 2;
	}
	regs408[r][0] = (p->start & 0xffffff) - 0x4000;
	regs408[r][1] = (p->end & 0xffffff) - 0x4000;
	regs408[r][2 + g] = p->apc & 0xffffff;
	return 0;
}
