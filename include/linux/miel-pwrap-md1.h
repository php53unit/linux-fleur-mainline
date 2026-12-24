/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_MD1_RAIL411_API_H
#define MIEL_MD1_RAIL411_API_H

#include <linux/types.h>

/* Сырые значения PMIC. Снимок не подтверждает остановку MD1. */
struct miel_md1_rail411 {
	u16 vmodem_set;
	u16 vmodem_actual;
	u16 vsram_others;
	u16 vsram_core;
};

int miel_pwrap_md1_rail411_snapshot(struct miel_md1_rail411 *out);
/*
 * Вызывать только после подтверждения владения общими линиями и выбора
 * сетки питания платы. target_vm берётся из подтверждённого профиля.
 * restore разрешён лишь после аппаратного подтверждения остановки MD1.
 * При неоднозначной записи сессия блокируется до перезагрузки.
 */
int miel_pwrap_md1_rail411_prepare(bool core, u8 expected_vm, u8 target_vm,
				  u8 expected_sram);
int miel_pwrap_md1_rail411_restore(void);
#endif
