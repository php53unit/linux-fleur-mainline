/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _MIEL_LPM_FLOW_H
#define _MIEL_LPM_FLOW_H

#include <linux/crc32.h>
#include <linux/errno.h>
#include <linux/types.h>

/* MT6781, исходный формат PSCI 0.2, уровень кластера с потерей контекста. */
#define MIEL_IDLE_STATE	0x01010100
#define MIEL_CPUS	8
#define MIEL_ALL	GENMASK(7, 0)
#define MIEL_IPI_SPM	11
#define MIEL_GET_MCDI	0x4d000002
#define MIEL_SBUF_MIN	0x20000
#define MIEL_SBUF_END	0x28000
#define MIEL_MBOX_WORDS	13

enum miel_lpm_step {
	LPM_READY = 1, LPM_ENTER, LPM_LAST, LPM_LEAVE, LPM_FIRST,
	LPM_DONE, LPM_ABORT, LPM_SYSTEM_CALL, LPM_SYSTEM_REJECT,
	LPM_SYSTEM_RETURN,
};

struct miel_lpm_frame {
	__le32 magic;
	__le16 tag;
	u8 step;
	u8 cpu;
	__le32 rc;
	__le32 crc;
};

static inline void miel_lpm_frame_init(struct miel_lpm_frame *f, u16 tag,
				       u8 step, u8 cpu, int rc)
{
	static_assert(sizeof(*f) == 16);
	f->magic = cpu_to_le32(0x314c4d50); /* PML1 */
	f->tag = cpu_to_le16(tag);
	f->step = step;
	f->cpu = cpu;
	f->rc = cpu_to_le32(rc);
	f->crc = cpu_to_le32(crc32_le(~0U, (const u8 *)f, 12) ^ ~0U);
}

static inline bool miel_sbuf_valid(u32 off)
{
	return IS_ALIGNED(off, sizeof(u32)) && off >= MIEL_SBUF_MIN &&
	       off <= MIEL_SBUF_END - MIEL_MBOX_WORDS * sizeof(u32);
}

/* Стабильный снимок MCDI после настройки владельцем, без записи BUCK/PLL. */
static inline bool miel_mcdi_ready(u32 ap, u32 ctrl, u32 buck, u32 pll,
				   u32 before, u32 after)
{
	return (ap == 1 || ap == 0x6360) && (ctrl == 7 || ctrl == 15) &&
	       buck == 2 && pll == 2 && before == after &&
	       (before == 2 || before == 3);
}

struct miel_round {
	u8 inside;
	bool full, reached;
	int error;
};

/* Входы и выходы сериализуются, ожидания остальных CPU под замком нет. */
static inline int miel_join(struct miel_round *r, unsigned int cpu)
{
	if (r->error)
		return r->error;
	if (cpu >= MIEL_CPUS || (r->inside & BIT(cpu)))
		return -EINVAL;
	WRITE_ONCE(r->inside, r->inside | BIT(cpu));
	r->full = r->inside == MIEL_ALL;
	return r->full;
}

static inline int miel_leave(struct miel_round *r, unsigned int cpu)
{
	bool first = r->full;

	if (cpu >= MIEL_CPUS || !(r->inside & BIT(cpu)))
		return -EINVAL;
	WRITE_ONCE(r->inside, r->inside & ~BIT(cpu));
	r->full = false;
	return first;
}

/* Чистая логика последнего входа и первого выхода. Блокировка снаружи. */
struct miel_lpm_actions {
	bool (*ready)(void);
	int (*cluster_enter)(void);
	int (*cluster_exit)(void);
	int (*mark)(enum miel_lpm_step step, int rc);
};

static inline int miel_before_suspend(struct miel_round *r,
				      const struct miel_lpm_actions *act, unsigned int cpu)
{
	int last = miel_join(r, cpu);
	int ret;

	if (last < 0)
		return last;
	if (last) {
		ret = act->ready() ? act->cluster_enter() : -EBUSY;
		if (ret)
			goto undo;
	}
	ret = act->mark(last ? LPM_LAST : LPM_ENTER, 0);
	if (!ret) {
		r->reached |= last;
		return 0;
	}
	if (last)
		act->cluster_exit();
undo:
	miel_leave(r, cpu);
	return ret;
}

static inline int miel_after_suspend(struct miel_round *r,
				     const struct miel_lpm_actions *act, unsigned int cpu, int rc)
{
	int first = miel_leave(r, cpu);
	int restore, tx;

	if (first < 0)
		return first;
	restore = first ? act->cluster_exit() : 0;
	tx = act->mark(first ? LPM_FIRST : LPM_LEAVE, rc ?: restore);
	return rc ?: restore ?: tx;
}

#endif
