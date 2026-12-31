/* SPDX-License-Identifier: GPL-2.0-only */
enum reg77 { CON0, OP_EN, OP_CFG, CON1, ANA, NREG77 };
struct state77 { u16 word[NREG77]; };
static bool off77(const struct state77 *s)
{
	return !(s->word[CON0] & 3) && (s->word[OP_EN] & 15) == 1 &&
		!(s->word[OP_CFG] & 14) && !(s->word[CON1] & 0xc000) &&
		(s->word[ANA] & 0xf0f) == 0xc00;
}
static const u16 masks247[] = { 0x3, 0xf, 0xe, 0xc000, 0xf0f };
static const struct state77 samples247[] = {
	{ .word = { 0x0, 0x1, 0x0, 0x0, 0xc00 } },
	{ .word = { 0x0, 0x1, 0x0, 0x0, 0xc00 } },
	{ .word = { 0x0, 0x1, 0x0, 0x0, 0xc00 } },
};
