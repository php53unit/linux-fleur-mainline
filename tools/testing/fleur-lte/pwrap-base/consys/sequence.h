/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_CONSYS_SEQUENCE_H
#define MIEL_CONSYS_SEQUENCE_H
#include <linux/bits.h>
#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/string.h>
#include "miel-consys.h"

enum cs_area { CS_MCU, CS_OFF, CS_ON, CS_AFE, CS_RF, CS_AREAS };
enum cs_gate { CS_18, CS_28, CS_PINS, CS_RST, CS_CCIF, CS_DOMAIN, CS_GATES };

struct cs_io {
	enum cs_profile profile;
	bool locked;
	u64 generation;
	int (*proof)(struct cs_io *, struct cs_proof *);
	int (*sample)(struct cs_io *, struct cs_status *, struct cs_vcn *);
	int (*gate)(struct cs_io *, enum cs_gate, bool);
	u32 (*read)(struct cs_io *, enum cs_area, u32);
	void (*write)(struct cs_io *, enum cs_area, u32, u32);
	void (*wait)(struct cs_io *, u32);
};

static int cs_permit(struct cs_io *io)
{
	struct cs_proof p = {};
	int ret;

	if (io->profile != CS_TCXO && io->profile != CS_SHARED)
		return -EOPNOTSUPP;
	if (!io->generation || !io->proof)
		return -EACCES;
	ret = io->proof(io, &p);
	if (ret)
		return ret;
	if (p.generation != io->generation || p.clock != io->profile)
		return -ESTALE;
	return p.facts == CS_REQUIRED ? 0 : -EACCES;
}

struct cs_patch {
	enum cs_area area;
	u32 offset, mask, value;
	bool shared_only;
};

/* Только частные окна CONSYS. Запросы TOP_SPI не являются настройками
 * и не воспроизводятся при откате. Последним открывается доступ к A-die.
 */
static const struct cs_patch cs_patches[] = {
	{ CS_ON,  0x168, BIT(0), BIT(0) },
	{ CS_AFE, 0x030, U32_MAX, 0x40088 },
	{ CS_AFE, 0x104, U32_MAX, 0xa8808800 },
	{ CS_ON,  0x240, BIT(7), 0 },
	{ CS_ON,  0x204, 0xff01, 0x600, true },
	{ CS_ON,  0x200, 0xffff, 0x708, true },
	{ CS_ON,  0x500, BIT(0), BIT(0) },
};

struct cs_session {
	struct cs_io *io;
	bool spi_open;
	u32 gates, changed, saved[ARRAY_SIZE(cs_patches)], drive;
};

/* Состояние питания проверяется независимо от счётчиков Linux.
 * Переход SPM и защита четырёх каналов принадлежат провайдеру conn.
 */
static int cs_check(struct cs_session *s)
{
	struct cs_status a = {
		.mode23 = U32_MAX, .mode24 = U32_MAX, .drive = U32_MAX,
		.gpio12_mode = U8_MAX, .gpio12_dir = U8_MAX,
		.gpio12_out = U8_MAX, .ext_ready = true,
	};
	struct cs_vcn b;
	bool pins = s->gates & BIT(CS_PINS);
	bool power = s->gates & BIT(CS_DOMAIN);
	bool v18 = s->gates & BIT(CS_18), v28 = s->gates & BIT(CS_28);
	u32 prot = BIT(16) | BIT(13) | BIT(14);
	int ret = cs_permit(s->io);

	/* Незаполненное поле снимка нельзя принять за выключенную линию. */
	memset(&b, 0xff, sizeof(b));
	if (!ret)
		ret = s->io->sample(s->io, &a, &b);
	if (!ret)
		ret = cs_permit(s->io);

	if (ret)
		return ret;
	if (a.drive == U32_MAX)
		return -ENODATA;
	if (s->drive == U32_MAX)
		s->drive = a.drive & 0x7ffffff;
	if ((a.spm & BIT(1)) != (power ? BIT(1) : 0) ||
	    (a.spm2 & BIT(1)) != (power ? BIT(1) : 0) ||
	    (a.power & 0x1f) != (power ? 0x0d : 0x12) ||
	    (a.prot & prot) != (power ? 0 : prot) ||
	    (a.prot1 & BIT(18)) != (power ? 0 : BIT(18)) ||
	    !!(a.ccif & BIT(24)) == !!(s->gates & BIT(CS_CCIF)) ||
	    !!(a.swrst & BIT(12)) != !!(s->gates & BIT(CS_RST)))
		return -ESTALE;
	if ((a.mode23 & 0x70000000) != (pins ? 0x10000000 : 0) ||
	    (a.mode24 & 0x77777777) != (pins ? 0x11111111 : 0) ||
	    (a.drive & 0x7ffffff) != (pins ? 0x1209 : s->drive) ||
	    a.gpio12_mode || a.gpio12_dir || a.gpio12_out || a.ext_ready)
		return -ESTALE;
	if (b.req18 != v18 || b.status18 != (v18 ? 3 : 0) ||
	    b.req28 != v28 || b.status28 != (v28 ? 3 : 0) ||
	    b.bt33 || b.wifi33 || b.status33)
		return -ESTALE;
	return 0;
}

static int cs_wait(struct cs_session *s, enum cs_area area, u32 reg, u32 mask,
		   u32 want, u32 us)
{
	struct cs_io *io = s->io;
	int i, ret;

	for (i = 0; i < 10; i++) {
		ret = cs_check(s);
		if (ret)
			return ret;
		if ((io->read(io, area, reg) & mask) == want)
			return 0;
		io->wait(io, us);
	}
	return -ETIMEDOUT;
}

static int cs_identity(struct cs_session *s)
{
	struct cs_io *io = s->io;
	int ret = cs_wait(s, CS_OFF, 0x10, U32_MAX, 0x100b0000, 20000);

	if (ret)
		return ret;
	if ((io->read(io, CS_OFF, 0x1c) & 15) != 2 ||
	    (io->read(io, CS_MCU, 0) & 0xffff) != 0x8a00 ||
	    (io->read(io, CS_MCU, 4) & 0xffff) != 0x8a00)
		return -ENODEV;
	return 0;
}

static int cs_apply(struct cs_session *s, int n, bool on)
{
	const struct cs_patch *p = &cs_patches[n];
	struct cs_io *io = s->io;
	u32 old, value;
	int ret = cs_check(s);

	if (ret)
		return ret;
	old = io->read(io, p->area, p->offset);
	if (on) {
		if (p->area == CS_ON && p->offset == 0x500 && (old & p->mask))
			return -EUCLEAN;
		if ((old & p->mask) == p->value)
			return 0;
		/* Учёт до записи нужен при потере подтверждения. */
		s->saved[n] = old & p->mask;
		s->changed |= BIT(n);
		value = p->value;
	} else {
		if ((old & p->mask) == s->saved[n])
			return 0;
		if ((old & p->mask) != p->value)
			return -ESTALE;
		value = s->saved[n];
	}
	ret = cs_permit(io);
	if (ret)
		return ret;
	io->write(io, p->area, p->offset, (old & ~p->mask) | value);
	return (io->read(io, p->area, p->offset) & p->mask) == value ? 0 : -EIO;
}

#define CS_BUSY (BIT(0) | BIT(5))

static int cs_confirm(struct cs_session *s)
{
	struct cs_io *io = s->io;
	int i, ret = cs_check(s);

	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(cs_patches); i++) {
		const struct cs_patch *p = &cs_patches[i];

		if (io->profile == CS_TCXO && p->shared_only)
			continue;
		if ((io->read(io, p->area, p->offset) & p->mask) != p->value)
			return -EUCLEAN;
	}
	return 0;
}

static int cs_pair(struct cs_session *s, u16 *candidate)
{
	struct cs_io *io = s->io;
	int i, ret;
	u16 answer[2];

	for (i = 0; i < 2; i++) {
		ret = cs_wait(s, CS_RF, 0, CS_BUSY, 0, 500);
		if (ret)
			return ret;
		ret = cs_confirm(s);
		if (ret)
			return ret;
		if (io->read(io, CS_RF, 0) & CS_BUSY)
			return -EBUSY;
		ret = cs_permit(io);
		if (ret)
			return ret;
		io->write(io, CS_RF, 0x50, 0xb024);
		/* После установки адреса нельзя запускать обмен при отзыве
		 * владения или при появлении чужой транзакции. */
		if (cs_check(s) || (io->read(io, CS_RF, 0) & CS_BUSY))
			return -EUCLEAN;
		io->write(io, CS_RF, 0x54, 0);
		/* Без видимой активности нельзя отличить прежнее RDAT.
		 * Очень быстрый ответ может быть отвергнут. Повтора нет. */
		if (!(io->read(io, CS_RF, 0) & BIT(5)))
			return -ENODATA;
		ret = cs_wait(s, CS_RF, 0, CS_BUSY, 0, 500);
		if (ret)
			return ret;
		answer[i] = io->read(io, CS_RF, 0x58) >> 16;
		ret = cs_confirm(s);
		if (ret)
			return ret;
	}
	if (answer[0] != answer[1])
		return -EAGAIN;
	if (answer[0] != 0x6631)
		return -ENODEV;
	*candidate = answer[0];
	return 0;
}

static int cs_restore_patches(struct cs_session *s)
{
	struct cs_io *io = s->io;
	int i;

	/* Без подтверждения покоя не отключаем домен под незавершённой
	 * транзакцией.
	 */
	if (s->spi_open && cs_wait(s, CS_RF, 0, CS_BUSY, 0, 500))
		return -EUCLEAN;
	for (i = ARRAY_SIZE(cs_patches) - 1; i >= 0; i--)
		if ((s->changed & BIT(i)) && cs_apply(s, i, false))
			return -EUCLEAN;
	/* Ещё раз сверяем сохранённые поля непосредственно перед
	 * выключением домена. Остальные биты того же слова не наши.
	 */
	if (s->changed && cs_check(s))
		return -EUCLEAN;
	for (i = 0; i < ARRAY_SIZE(cs_patches); i++) {
		const struct cs_patch *p = &cs_patches[i];

		if ((s->changed & BIT(i)) &&
		    (io->read(io, p->area, p->offset) & p->mask) != s->saved[i])
			return -EUCLEAN;
	}
	return 0;
}

#endif
