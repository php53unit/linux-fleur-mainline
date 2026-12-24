/* SPDX-License-Identifier: GPL-2.0 */
#include <linux/clk-provider.h>
enum sp_bank { SP_INFRA, SP_SPM };
enum sp_offset {
	SP_CG_SET = 0xc0, SP_CG_CLR = 0xc4, SP_CG_STA = 0xc8,
	SP_PROT = 0x220, SP_ACK = 0x228, SP_PROT1 = 0x250, SP_ACK1 = 0x258,
	SP_SET = 0x2a0, SP_CLR = 0x2a4, SP_SET1 = 0x2a8, SP_CLR1 = 0x2ac,
	SP_CONFIG = 0, SP_STA = 0x16c, SP_STA2 = 0x170, SP_CTL = 0x304,
};
#define SP_CCIF BIT(24)
#define SP_CHANNELS (BIT(16) | BIT(13) | BIT(14))
#define SP_ALL (SP_CHANNELS | BIT(18))
#define SP_OFF 0x12
#define SP_ON 0x0d
#define SP_ATTEMPTS 50

struct sp_pair;
struct sp_clock {
	struct clk_hw hw;
	struct sp_pair *pair;
	struct device_node *np;
	u32 id;
};

/* Операции вызываются под mutex. Владелец удерживает право доступа
 * ко всему циклу, включая паузы и откат. Повторная проверка обязательна.
 */
struct sp_pair {
	struct sp_clock ccif, conn;
	struct mutex lock;
	int (*allowed)(struct sp_pair *);
	bool (*accepted)(struct sp_pair *, u32, bool);
	u32 (*read)(struct sp_pair *, enum sp_bank, u32);
	void (*write)(struct sp_pair *, enum sp_bank, u32, u32);
	void (*delay)(struct sp_pair *);
	u32 ctl, prot;
	bool gated, blocked;
};

static int sp_authorized(struct sp_pair *p)
{
	if (p->blocked)
		return -EUCLEAN;
	if (p->allowed(p))
		return -EACCES;
	/* POWERON_CONFIG_EN общий для всех доменов. Не выдаём себе
	 * глобальное разрешение ключом SPM и не сбрасываем чужой допуск.
	 */
	return p->read(p, SP_SPM, SP_CONFIG) & 1 ? 0 : -EACCES;
}

static u32 sp_protection(struct sp_pair *p, bool ack)
{
	return (p->read(p, SP_INFRA, ack ? SP_ACK : SP_PROT) & SP_CHANNELS) |
	       (p->read(p, SP_INFRA, ack ? SP_ACK1 : SP_PROT1) & BIT(18));
}

static bool sp_power_is(struct sp_pair *p, bool on)
{
	u32 a = p->read(p, SP_SPM, SP_STA);
	u32 b = p->read(p, SP_SPM, SP_STA2);

	return !!(a & BIT(1)) == on && !!(b & BIT(1)) == on;
}

/* При расхождении команды с последним собственным запросом нельзя
 * использовать сохранённое значение для перезаписи чужих изменений.
 */
static int sp_owned(struct sp_pair *p)
{
	int ret = sp_authorized(p);

	if (ret)
		return ret;
	if ((p->read(p, SP_SPM, SP_CTL) & 0x1f) != p->ctl ||
	    sp_protection(p, false) != p->prot ||
	    !!(p->read(p, SP_INFRA, SP_CG_STA) & SP_CCIF) != p->gated)
		return -ESTALE;
	return 0;
}

static int sp_settled(struct sp_pair *p)
{
	int ret = sp_owned(p);

	if (ret)
		return ret;
	if (sp_protection(p, true) != p->prot ||
	    !sp_power_is(p, p->ctl == SP_ON))
		return -ESTALE;
	return 0;
}

static int sp_wait(struct sp_pair *p, u32 bit, bool on)
{
	int i, ret;

	for (i = 0; i < SP_ATTEMPTS; i++) {
		ret = sp_owned(p);
		if (ret)
			return ret;
		if (!bit ? sp_power_is(p, on) :
		    (p->accepted && p->accepted(p, bit, on) &&
		     sp_protection(p, true) == p->prot && !sp_owned(p)))
			return 0;
		if (i + 1 < SP_ATTEMPTS)
			p->delay(p);
	}
	return -ETIMEDOUT;
}
static int sp_protect(struct sp_pair *p, u32 bit, bool protect)
{
	bool bank1 = bit == BIT(18);
	int ret = sp_owned(p);

	if (ret)
		return ret;
	if (p->ctl != SP_ON || p->gated || !sp_power_is(p, true))
		return -ESTALE;
	if (!!(p->prot & bit) == protect)
		return !!(sp_protection(p, true) & bit) == protect ? 0 : -ESTALE;
	p->write(p, SP_INFRA, protect ? (bank1 ? SP_SET1 : SP_SET) :
				       (bank1 ? SP_CLR1 : SP_CLR), bit);
	p->prot ^= bit;
	return sp_wait(p, bit, protect);
}
