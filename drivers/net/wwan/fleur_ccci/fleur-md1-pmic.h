/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_MD1_PMIC_H
#define FLEUR_MD1_PMIC_H

#include <linux/types.h>

struct device;
/* Вызовы сериализует поставщик MD1 на протяжении сеанса.
 * release допустим только после подтверждённой остановки MD1. */
int fleur_md1_pmic_acquire(struct device *dev);
int fleur_md1_pmic_prepare(void);
void fleur_md1_pmic_before_off(void);
int fleur_md1_pmic_unprepare(void);
/* Только отложенная сверка после выключения, без права на запись. */
bool fleur_md1_pmic_restore_pending(void);
int fleur_md1_pmic_release(void);
#endif
