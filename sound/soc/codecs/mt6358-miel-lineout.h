/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MT6358_MIEL_LINEOUT_H
#define MT6358_MIEL_LINEOUT_H

#include "mt6358.h"

/*
 * На Miel линейный выход получает правый канал, приёмник — левый.
 * Маски не затрагивают защиту выходов и питание параллельной записи.
 */
static const struct miel_lo_step {
	unsigned short reg, mask, value, wait_us;
} miel_lo_steps[] = {
	{ MT6358_AUDDEC_ANA_CON2, 0x4000, 0x4000, 0 },
	{ MT6358_AUDNCP_CLKDIV_CON1, 1, 1, 0 },
	{ MT6358_AUDNCP_CLKDIV_CON2, 0x1ff, 0x2c, 0 },
	{ MT6358_AUDNCP_CLKDIV_CON0, 1, 1, 0 },
	{ MT6358_AUDNCP_CLKDIV_CON4, 3, 3, 0 },
	{ MT6358_AUDNCP_CLKDIV_CON3, 1, 0, 250 },
	{ MT6358_AUDDEC_ANA_CON14, 0x1055, 0x1055, 0 },
	{ MT6358_AUDDEC_ANA_CON15, 1, 1, 100 },
	{ MT6358_ZCD_CON0, 0xffff, 0, 0 },
	/* Оба каскада стартуют на -10 дБ, громкость регулирует PipeWire. */
	{ MT6358_ZCD_CON1, 0x0f9f, 0x0912, 0 },
	{ MT6358_ZCD_CON3, 0x001f, 0x0012, 0 },
	{ MT6358_AUDDEC_ANA_CON12, 0x01ff, 0x0055, 0 },
	{ MT6358_AUDDEC_ANA_CON11, 0xffff, 0x4900, 0 },
	{ MT6358_AUDDEC_ANA_CON7, 0x0100, 0x0100, 0 },
	{ MT6358_AUDDEC_ANA_CON9, 0xff00, 0, 0 },
	{ MT6358_AUDDEC_ANA_CON10, 0xffff, 0, 0 },
	{ MT6358_AUDDEC_ANA_CON6, 0x008f, 0x0080, 0 },
	{ MT6358_AUDDEC_ANA_CON6, 2, 2, 0 },
	{ MT6358_AUDDEC_ANA_CON6, 1, 1, 0 },
	{ MT6358_AUDDEC_ANA_CON7, 2, 2, 0 },
	{ MT6358_AUDDEC_ANA_CON7, 1, 1, 0 },
	{ MT6358_AUDDEC_ANA_CON13, 1, 1, 0 },
	{ MT6358_AUDDEC_ANA_CON0, 0x000f, 0x000f, 0 },
	{ MT6358_AUDDEC_ANA_CON9, 1, 1, 0 },
	{ MT6358_AUDDEC_ANA_CON6, 0x000c, 0x0008, 0 },
	{ MT6358_AUDDEC_ANA_CON7, 0x000c, 0x0004, 0 },
};

struct miel_lo_state {
	unsigned int saved[ARRAY_SIZE(miel_lo_steps)];
	unsigned int count;
};

static int miel_lo_stop(struct regmap *map, struct miel_lo_state *state)
{
	int err = 0, ret;
	unsigned int i = state->count;

	while (i) {
		const struct miel_lo_step *s = &miel_lo_steps[--i];

		/* Импульс обновления делителя не является сохраняемым битом. */
		if (s->reg == MT6358_AUDNCP_CLKDIV_CON0)
			continue;
		ret = regmap_update_bits(map, s->reg, s->mask, state->saved[i]);
		if (ret && !err)
			err = ret;
	}
	if (!err)
		state->count = 0;
	return err;
}

static int miel_lo_start(struct regmap *map, struct miel_lo_state *state)
{
	unsigned int i, value;
	int ret;

	if (state->count)
		return -EBUSY;
	ret = regmap_read(map, MT6358_AUDDEC_ANA_CON0, &value);
	if (ret || (value & 0x000f))
		return ret ? ret : -EBUSY;
	for (i = 0; i < ARRAY_SIZE(miel_lo_steps); i++) {
		const struct miel_lo_step *s = &miel_lo_steps[i];

		ret = regmap_read(map, s->reg, &state->saved[i]);
		if (ret)
			goto rollback;
		/* Тайм-аут транспорта возможен и после фактической записи. */
		state->count = i + 1;
		if (s->reg == MT6358_AUDNCP_CLKDIV_CON0)
			ret = regmap_write(map, s->reg, s->value);
		else
			ret = regmap_update_bits(map, s->reg, s->mask, s->value);
		if (ret)
			goto rollback;
		if (s->wait_us)
			usleep_range(s->wait_us, s->wait_us + 20);
	}
	ret = regmap_read(map, MT6358_AUDDEC_ANA_CON0, &value);
	if (!ret && (value & 0x000f) != 0x000f)
		ret = -EIO;
	if (!ret)
		ret = regmap_read(map, MT6358_AUDDEC_ANA_CON6, &value);
	if (!ret && (value & 0x008f) != 0x008b)
		ret = -EIO;
	if (!ret)
		ret = regmap_read(map, MT6358_AUDDEC_ANA_CON7, &value);
	if (!ret && (value & 0x010f) != 0x0107)
		ret = -EIO;
	if (!ret)
		return 0;
rollback:
	if (miel_lo_stop(map, state))
		return -EIO;
	return ret;
}
#endif
