/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_PWRAP_H
#define MIEL_PWRAP_H
#include <linux/types.h>

struct miel_calibration {
	u16 tdet, deg, vts, slope;
};

struct miel_radio {
	u16 vcn18, vcn28, vcn33_bt, vcn33_wifi;
	u16 vs2, vs2_sleep, vs2_vote;
};

/* Пары EN:STB относятся к одной физической линии VCN33, даже когда
 * у BT и Wi-Fi разные биты запроса. Код VS2 не является измерением.
 */
struct miel_supply {
	struct miel_radio request;
	u16 status18, status28, status33;
	u16 vs2_code, vs2_enable, vs2_voters;
};

/* Только синхронный callback VCN18. Вне запроса возвращает -EACCES.
 * При -EUCLEAN исход переключения неизвестен, повтор запрещён. */
int miel_vcn18_commit44(bool on);
int miel_pwrap_snapshot(struct miel_supply *out);

/* Вызовы могут спать. Выходные данные действительны только при возврате 0.
 * У клиентов нет прямого доступа к регистрам или произвольной записи. */
int miel_pwrap_sd(void);
int miel_pwrap_calibration(struct miel_calibration *cal);
int miel_pwrap_sample(unsigned int ch, u16 *raw);
int miel_pwrap_gauge(bool car, u16 *low, u16 *high);
int miel_pwrap_rail(unsigned int id, u16 *code);
int miel_pwrap_radio(struct miel_radio *out);

#endif
