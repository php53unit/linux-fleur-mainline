/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_WMT408_H
#define MIEL_WMT408_H
/* Только внутри активного сеанса. Передача результата двух чтений RF-SPI
 * однократна. Ошибка запрещает выбор прошивки и вызов probe. */
int miel_emi_check407(void);
int miel_wmt_accept408(u32 adie);
int miel_wmt_wifi408(int (*probe)(void));
#endif
