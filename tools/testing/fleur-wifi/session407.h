/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_SESSION407_H
#define MIEL_SESSION407_H
#include "lease342.h"
#include "owner406.h"

/* Только синхронный вызов из сеанса резервов. Внешние задачи не получают
 * транспорт. Повторный запрос EMI18 при привязке AXI только сверяет профиль. */
struct start407 {
	int (*init)(void);
	int (*capture)(void *);
	void *ctx;
	const char *stage;
};
int miel_emi_boot407(struct start407 *start);
int miel_emi_check407(void);
int miel_gen4m_init407(void);
#endif
