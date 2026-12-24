/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_OWNER32_H
#define MIEL_OWNER32_H
#include "miel-consys.h"
struct sp_pair;
struct reset_control;

/* Владелец держит устройство, исключительные права SCPSYS, GPIO, PMIC,
 * HIF и EMI до возврата. На -EUCLEAN сохраняет захват и блокирует повторы.
 * proof и hif_live не спят и не заходят в WACS2, CCF или mutex SCPSYS.
 * protect_off требует отдельного подтверждения каждой команды при ACK
 * 0x50000. hif_check подтверждает новое событие HCLK/OSC через 200 мкс.
 * Нет гарантии хотя бы одного поля — указатель отсутствует или ошибка.
 */
struct miel_owner32 {
	struct sp_pair *sp;
	struct reset_control *reset;
	u64 epoch;
	int (*proof)(struct device *, struct cs_proof *);
	int (*pins)(struct device *, bool);
	int (*pin_state)(struct device *, struct cs_status *);
	int (*protect_off)(struct device *, bool);
	int (*hif_check)(struct device *, u64);
	bool (*hif_live)(struct device *, u64);
};

int miel_v32_probe(struct device *, const struct miel_owner32 *, u16 *);

/* Владелец сообщает биты в исходных позициях. Нулевой REQ при остатке
 * ACK допустим только при отдельном подтверждении protect_off. */
static inline bool baseline32(const int v[10])
{
	return !v[0] && !v[1] && !v[2] && v[3] == 1 && !v[4] && !v[5] &&
	       v[6] == 0x50000 && !v[7] && !v[8] && !v[9];
}

#endif
