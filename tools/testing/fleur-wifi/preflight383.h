/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_CONSYS_PREFLIGHT_H
#define MIEL_CONSYS_PREFLIGHT_H

#include <linux/types.h>

enum pf_bank { PF_PMIC, PF_SPM, PF_INFRA };
enum pf_state { PF_UNKNOWN, PF_OFF, PF_ON };
enum pf_protection { PF_MISMATCH, PF_PROTECTED, PF_PARTIAL, PF_RELEASED };

/* Права только на чтение. epoch ненулевой, общий для трёх владельцев.
 * Владелец удерживает привязку и доступность шин до release. */
enum pf_access {
	PF_MIEL_B = 1, PF_MT6366 = 2, PF_PMIC_READ = 4,
	PF_SPM_READ = 8, PF_INFRA_READ = 16, PF_LIVE = 32,
};
struct pf_owner {
	void *ctx;
	int (*acquire)(void *ctx, __u64 *epoch);
	int (*check)(void *ctx, __u64 *epoch, __u32 *access);
	int (*read)(void *ctx, enum pf_bank bank, __u16 offset, __u32 *word);
	void (*release)(void *ctx);
};

struct pf_report {
	__u64 epoch;
	__u8 request, op_en, op_cfg, en, stb, vosel, vocal;
	__u8 xo_mode, xo_en_m;
	__u8 sta, sta2, ctl, ccif_gated;
	/* Маски оставлены в исходных позициях битов INFRACFG. */
	__u32 protect, ack;
	enum pf_state vcn18, domain;
	enum pf_protection protection;
};

/* После успешного acquire всегда ровно один release. При ошибке
 * результат обнулён. Даже согласованный снимок не даёт прав записи. */
int miel_consys_preflight(const struct pf_owner *owner, struct pf_report *out);

/* Вложение сохраняет размер результата V1 для уже собранных клиентов.
 * LP — запрошенная настройка. При ошибке весь результат недействителен. */
struct pf_report_v2 {
	struct pf_report base;
	__u8 lp;
	/* Полные слова v383: по ним видны владельцы битов за пределами CONN. */
	__u32 raw_prot, raw_ack, raw_prot1, raw_ack1, raw_cg;
	__u32 raw_sta, raw_sta2, raw_ctl;
};

int miel_consys_preflight_v2(const struct pf_owner *owner, struct pf_report_v2 *out);

#endif
