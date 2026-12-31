/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_CONSYS_H
#define MIEL_CONSYS_H
#include <linux/types.h>

struct device;

enum cs_profile { CS_UNKNOWN, CS_TCXO, CS_SHARED };

/* Ответ владельца под непрерывной блокировкой. Общие регистры доступны
 * только через их драйверы. Биты передаются в исходных позициях.
 */
struct cs_status {
	u32 spm, spm2, power, prot, prot1, ccif, swrst;
	u32 mode23, mode24, drive;
	u8 gpio12_mode, gpio12_dir, gpio12_out;
	bool ext_ready;
};

/* Предоставляет владелец платы. Каждый признак подтверждается на
 * текущем поколении. Исторические данные и один Alive недостаточны.
 * CS_FENCE означает, что питание и pinctrl изолированы от GPIO12,
 * внешнего регулятора и смежных полей общего PMIC.
 */
enum cs_fact {
	CS_BOOT_B, CS_XO_CONFIRMED, CS_CONSYS_OWNED, CS_RF_OWNED,
	CS_PMIC_OWNED, CS_OLD_SSPM, CS_EMI_READY, CS_POWER_READY,
	CS_FENCE, CS_RESTORE_READY, CS_PWRAP_LEASE, CS_FACTS
};

#define CS_REQUIRED (GENMASK(CS_FACTS - 1, 0) & ~BIT(CS_OLD_SSPM))
struct cs_proof {
	u64 generation;
	enum cs_profile clock;
	u32 facts;
};

/* Снимок запросов и фактических EN:STB регуляторов от владельца PMIC.
 * Нет интерфейса произвольного чтения или записи регистра.
 */
struct cs_vcn {
	u16 req18, req28, bt33, wifi33, status18, status28, status33;
};

#endif
