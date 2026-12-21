// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_ROM_LIVE406_H
#define MIEL_ROM_LIVE406_H

/* Вход вызывается при удержании сеанса EMI. Отсутствие поставщика
 * доказательств означает отказ до передачи управления Gen4m. */
struct rom_live406 {
	const struct miel_gen4m_live406 *owner;
	int (*enter)(const struct miel_gen4m_live406 *);
};

static int rom_live406_run(const struct rom_live406 *live, u32 answer,
			   unsigned int verified_parts, int reset_status)
{
	if (answer != 0x1d1e || verified_parts != 0xf || reset_status != 0)
		return -ESTALE;
	if (!live || !live->owner || !live->enter || !live->owner->check ||
	    !live->owner->use || !live->owner->quiesce || !live->owner->stopped)
		return -ENODATA;
	return live->enter(live->owner);
}
#endif
