// SPDX-License-Identifier: GPL-2.0
/* Чтение через владельцев. Без привязки устройства и без собственного MMIO. */
#ifdef __KERNEL__
#include <linux/module.h>
#include <linux/string.h>
#else
#include <errno.h>
#include <string.h>
#endif
#include "preflight383.h"

enum field {
	REQ, OP_EN, OP_CFG, DA, ANA, XO, STA, STA2, CTL, CCIF,
	PROT, ACK, PROT1, ACK1,
	RAW_PROT, RAW_ACK, RAW_PROT1, RAW_ACK1, RAW_CG,
	RAW_STA, RAW_STA2, RAW_CTL, COUNT
};

/* MT6366 и MT6781. CW18 выбирает диагностический канал записью,
 * поэтому для XO_WCN доступны только настройки EXTBUF2 в CW00. */
static const struct {
	enum pf_bank bank;
	__u16 offset;
	__u32 mask;
} fields[COUNT] = {
	[REQ]    = { PF_PMIC,  0x1c58, 0x0003 },
	[OP_EN]  = { PF_PMIC,  0x1c5a, 0x000f },
	[OP_CFG] = { PF_PMIC,  0x1c60, 0x000e },
	[DA]     = { PF_PMIC,  0x1c66, 0xc000 },
	[ANA]    = { PF_PMIC,  0x1e8c, 0x0f0f },
	[XO]     = { PF_PMIC,  0x0788, 0x0038 },
	[STA]    = { PF_SPM,   0x016c, 0x0002 },
	[STA2]   = { PF_SPM,   0x0170, 0x0002 },
	[CTL]    = { PF_SPM,   0x0304, 0x001f },
	[CCIF]   = { PF_INFRA, 0x00c8, 0x01000000 },
	[PROT]   = { PF_INFRA, 0x0220, 0x16000 },
	[ACK]    = { PF_INFRA, 0x0228, 0x16000 },
	[PROT1]  = { PF_INFRA, 0x0250, 0x40000 },
	[ACK1]   = { PF_INFRA, 0x0258, 0x40000 },
	[RAW_PROT]  = { PF_INFRA, 0x0220, 0xffffffff },
	[RAW_ACK]   = { PF_INFRA, 0x0228, 0xffffffff },
	[RAW_PROT1] = { PF_INFRA, 0x0250, 0xffffffff },
	[RAW_ACK1]  = { PF_INFRA, 0x0258, 0xffffffff },
	[RAW_CG]    = { PF_INFRA, 0x00c8, 0xffffffff },
	[RAW_STA]   = { PF_SPM,   0x016c, 0xffffffff },
	[RAW_STA2]  = { PF_SPM,   0x0170, 0xffffffff },
	[RAW_CTL]   = { PF_SPM,   0x0304, 0xffffffff },
};

static int validate(const struct pf_owner *o, __u64 epoch)
{
	__u32 access = 0;
	__u64 now = 0;
	int ret = o->check(o->ctx, &now, &access);

	if (ret)
		return ret < 0 ? ret : -EIO;
	if (access != (PF_MIEL_B | PF_MT6366 | PF_PMIC_READ |
		       PF_SPM_READ | PF_INFRA_READ | PF_LIVE))
		return -EACCES;
	if (epoch != now)
		return -ESTALE;
	return 0;
}

static void decode(const __u32 *v, struct pf_report *r, struct pf_report_v2 *v2)
{
	r->request = v[REQ] & 1;
	r->op_en = v[OP_EN];
	r->op_cfg = v[OP_CFG];
	r->en = v[DA] >> 15;
	r->stb = (v[DA] >> 14) & 1;
	r->vosel = v[ANA] >> 8;
	r->vocal = v[ANA] & 15;
	r->xo_mode = (v[XO] >> 3) & 3;
	r->xo_en_m = v[XO] >> 5;
	r->sta = v[STA] >> 1;
	r->sta2 = v[STA2] >> 1;
	r->ctl = v[CTL];
	r->ccif_gated = v[CCIF] >> 24;
	r->protect = v[PROT] | v[PROT1];
	r->ack = v[ACK] | v[ACK1];

	/* Запрос и физические статусы могут расходиться даже на стабильном
	 * снимке. Возвращаем исходные поля, не угадывая состояние. */
	if (!r->request && !r->en && !r->stb)
		r->vcn18 = PF_OFF;
	else if (r->request && r->en && r->stb)
		r->vcn18 = PF_ON;
	if (!r->sta && !r->sta2 && r->ctl == 0x12)
		r->domain = PF_OFF;
	else if (r->sta && r->sta2 && r->ctl == 0x0d)
		r->domain = PF_ON;
	if (r->protect == r->ack) {
		if (!r->ack)
			r->protection = PF_RELEASED;
		else if (r->ack == 0x56000)
			r->protection = PF_PROTECTED;
		else
			r->protection = PF_PARTIAL;
	}
	if (v2) {
		v2->raw_prot = v[RAW_PROT];
		v2->raw_ack = v[RAW_ACK];
		v2->raw_prot1 = v[RAW_PROT1];
		v2->raw_ack1 = v[RAW_ACK1];
		v2->raw_cg = v[RAW_CG];
		v2->raw_sta = v[RAW_STA];
		v2->raw_sta2 = v[RAW_STA2];
		v2->raw_ctl = v[RAW_CTL];
	}
}

static int collect(const struct pf_owner *o, struct pf_report *out, __u8 *lp,
		   struct pf_report_v2 *v2)
{
	__u32 first[COUNT];
	__u64 epoch = 0;
	unsigned int pass, i;
	int ret;

	if (!out)
		return -EINVAL;
	memset(out, 0, sizeof(*out));
	if (!o || !o->ctx || !o->acquire || !o->check || !o->read || !o->release)
		return -EINVAL;
	ret = o->acquire(o->ctx, &epoch);
	if (ret)
		return ret < 0 ? ret : -EIO;
	/* Сравниваем уже первое чтение с поколением захвата. */
	if (!epoch) {
		ret = -ESTALE;
		goto done;
	}
	for (pass = 0; pass < 2; pass++) {
		for (i = 0; i < COUNT; i++) {
			__u32 word = ~0U;
			int err;

			ret = validate(o, epoch);
			if (ret)
				goto done;
			err = o->read(o->ctx, fields[i].bank, fields[i].offset, &word);
			ret = validate(o, epoch);
			if (ret)
				goto done;
			/* PMIC возвращает 16 бит без расширения знака.
			 * Все единицы также ловят пропуск заполнения слова. */
			if (err || word == ~0U ||
			    (fields[i].bank == PF_PMIC && word >= 0xffff)) {
				ret = err < 0 ? err : -EIO;
				goto done;
			}
			word &= fields[i].mask;
			/* V1 не обещал стабильности LP. Его читатели по-прежнему
			 * зависят только от запроса в том же слове CON0. */
			if (i == REQ && !lp)
				word &= 1;
			if (!pass)
				first[i] = word;
			else if (first[i] != word) {
				ret = -EAGAIN;
				goto done;
			}
		}
	}
	out->epoch = epoch;
	decode(first, out, v2);
	if (lp)
		*lp = first[REQ] >> 1;
done:
	o->release(o->ctx);
	return ret;
}

int miel_consys_preflight(const struct pf_owner *o, struct pf_report *out)
{
	return collect(o, out, NULL, NULL);
}

int miel_consys_preflight_v2(const struct pf_owner *o, struct pf_report_v2 *out)
{
	if (!out)
		return -EINVAL;
	memset(out, 0, sizeof(*out));
	return collect(o, &out->base, &out->lp, out);
}
#ifdef __KERNEL__
EXPORT_SYMBOL_GPL(miel_consys_preflight);
EXPORT_SYMBOL_GPL(miel_consys_preflight_v2);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel MT6781 passive CONSYS preflight, no hardware binding");
#endif
