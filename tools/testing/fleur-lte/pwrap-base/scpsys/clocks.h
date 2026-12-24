/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_SCPSYS_CORE_H
#define MIEL_SCPSYS_CORE_H
#include <linux/clk.h>
#include <linux/clk-provider.h>
#include <linux/delay.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include "../consys/miel-consys.h"

/* Смещения MT6781. Алиасы SET/CLR не читаются. В банке PROT1
 * для CONN выделен только бит 18, остальные три бита относятся к PROT.
 */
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

static int sp_gate(struct sp_pair *p, bool gated)
{
	int ret = sp_settled(p);
	int i;

	if (ret)
		return ret;
	if (p->ctl != SP_OFF || p->prot != SP_ALL || p->gated == gated)
		return -EBUSY;
	p->write(p, SP_INFRA, gated ? SP_CG_SET : SP_CG_CLR, SP_CCIF);
	p->gated = gated;
	for (i = 0; i < SP_ATTEMPTS; i++) {
		if (sp_authorized(p))
			return -EUCLEAN;
		if (!!(p->read(p, SP_INFRA, SP_CG_STA) & SP_CCIF) == gated)
			return sp_settled(p) ? -EUCLEAN : 0;
		if (i + 1 < SP_ATTEMPTS)
			p->delay(p);
	}
	/* У CCIF нет отдельного регистра запроса. Позднее исполнение
	 * неотличимо от отказа, встречную команду не посылаем.
	 */
	return -EUCLEAN;
}

static int sp_control(struct sp_pair *p, u32 bit, bool set)
{
	u32 old, next;
	int ret = sp_owned(p);

	if (ret)
		return ret;
	if (p->prot != SP_ALL || sp_protection(p, true) != SP_ALL || p->gated)
		return -ESTALE;
	if (((bit == BIT(0) && set) || ((bit == BIT(1) || bit == BIT(4)) && !set))
	    && !sp_power_is(p, true))
		return -ESTALE;
	old = p->read(p, SP_SPM, SP_CTL);
	if ((old & 0x1f) != p->ctl)
		return -ESTALE;
	next = set ? old | bit : old & ~bit;
	if (next != old) {
		p->write(p, SP_SPM, SP_CTL, next);
		p->ctl = next & 0x1f;
	}
	return sp_owned(p);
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

/* Два запроса питания предшествуют общему ожиданию двух статусов.
 * Порядок отключения по clk-mt6781-pg.c отличается от простого
 * разворота запуска, в частности для изоляции и снятия сброса.
 */
static int sp_domain(struct sp_pair *p, bool on)
{
	static const u8 release[] = { 16, 13, 14, 18 };
	int i, ret;

	if (p->gated)
		return -EACCES;
	if (!on && p->prot != SP_ALL) {
		for (i = ARRAY_SIZE(release) - 1; i >= 0; i--) {
			ret = sp_protect(p, BIT(release[i]), true);
			if (ret)
				return ret;
		}
	}
	if (!on) {
		ret = sp_control(p, BIT(1), true);
		if (!ret)
			ret = sp_control(p, BIT(4), true);
		if (!ret)
			ret = sp_control(p, BIT(0), false);
		if (ret)
			return ret;
	}
	ret = sp_control(p, BIT(2), on);
	if (!ret)
		ret = sp_control(p, BIT(3), on);
	if (!ret)
		ret = sp_wait(p, 0, on);
	if (ret || !on)
		return ret;
	ret = sp_control(p, BIT(4), false);
	if (!ret)
		ret = sp_control(p, BIT(1), false);
	if (!ret)
		ret = sp_control(p, BIT(0), true);
	for (i = 0; !ret && i < ARRAY_SIZE(release); i++)
		ret = sp_protect(p, BIT(release[i]), false);
	return ret;
}

static int sp_prepare(struct clk_hw *hw)
{
	struct sp_clock *clock = container_of(hw, struct sp_clock, hw);
	struct sp_pair *p = clock->pair;
	int ret;

	guard(mutex)(&p->lock);
	ret = sp_settled(p);
	if (ret) {
		if (p->gated)
			return ret;
		p->blocked = true;
		return -EUCLEAN;
	}
	if (clock == &p->ccif) {
		ret = sp_gate(p, false);
	} else {
		if (p->gated || p->ctl != SP_OFF || p->prot != SP_ALL)
			return -EACCES;
		ret = sp_domain(p, true);
		if (!ret)
			ret = sp_settled(p);
		/* Только подтверждённый собственный запрос допускает откат
		 * после тайм-аута. При потере владения больше ничего не пишем.
		 */
		if (ret == -ETIMEDOUT && !sp_domain(p, false) && !sp_settled(p))
			return ret;
		if (ret)
			ret = -EUCLEAN;
	}
	if (ret == -EUCLEAN)
		p->blocked = true;
	return ret;
}

static void sp_unprepare(struct clk_hw *hw)
{
	struct sp_clock *clock = container_of(hw, struct sp_clock, hw);
	struct sp_pair *p = clock->pair;
	int ret;

	guard(mutex)(&p->lock);
	ret = sp_settled(p);
	if (!ret)
		ret = clock == &p->ccif ? sp_gate(p, true) : sp_domain(p, false);
	/* CCF не возвращает ошибку unprepare потребителю. Обязательная
	 * сверка после clk_disable_unprepare обнаружит запрет через sample.
	 */
	if (ret || sp_settled(p))
		p->blocked = true;
}

static const struct clk_ops sp_ops = {
	.prepare = sp_prepare,
	.unprepare = sp_unprepare,
};

static struct clk_hw *sp_lookup(struct of_phandle_args *a, void *data)
{
	struct sp_clock *c = data;

	if (a->np != c->np || a->args_count != 1 || a->args[0] != c->id)
		return ERR_PTR(-EINVAL);
	return &c->hw;
}

static int sp_add(struct sp_pair *p, struct sp_clock *c, struct device_node *np,
		  const char *name, u32 id)
{
	struct clk_init_data init = {
		.name = name, .ops = &sp_ops, .flags = CLK_IGNORE_UNUSED,
	};
	struct of_phandle_args spec = { .np = np, .args_count = 1, .args = { id } };
	struct clk *existing;
	u32 cells;
	int ret;

	if (!np || !of_device_is_available(np) ||
	    of_property_read_u32(np, "#clock-cells", &cells) || cells != 1 ||
	    of_property_present(np, "assigned-clocks"))
		return -ENODEV;
	existing = of_clk_get_from_provider(&spec);
	if (!IS_ERR(existing)) {
		clk_put(existing);
		return -EBUSY;
	}
	if (PTR_ERR(existing) != -EPROBE_DEFER)
		return PTR_ERR(existing);
	c->pair = p;
	c->np = np;
	c->id = id;
	c->hw.init = &init;
	ret = clk_hw_register(NULL, &c->hw);
	if (ret)
		return ret;
	ret = of_clk_add_hw_provider(np, sp_lookup, c);
	if (ret)
		clk_hw_unregister(&c->hw);
	return ret;
}

static void sp_del(struct sp_clock *c)
{
	of_clk_del_provider(c->np);
	clk_hw_unregister(&c->hw);
}

static int sp_register(struct sp_pair *p, struct device_node *infra, struct device_node *spm)
{
	int ret;

	mutex_init(&p->lock);
	p->ctl = SP_OFF;
	p->prot = SP_ALL;
	p->gated = true;
	ret = sp_add(p, &p->ccif, infra, "miel_ccif4_ap", 102);
	if (ret)
		return ret;
	ret = sp_add(p, &p->conn, spm, "miel_pg_conn", 2);
	if (ret)
		sp_del(&p->ccif);
	return ret;
}

static void sp_unregister(struct sp_pair *p)
{
	sp_del(&p->conn);
	sp_del(&p->ccif);
}

static int sp_sample(struct sp_pair *p, struct cs_status *status)
{
	int ret;

	guard(mutex)(&p->lock);
	ret = sp_settled(p);
	if (ret)
		goto fault;
	status->spm = p->read(p, SP_SPM, SP_STA);
	status->spm2 = p->read(p, SP_SPM, SP_STA2);
	status->power = p->read(p, SP_SPM, SP_CTL);
	status->ccif = p->read(p, SP_INFRA, SP_CG_STA);
	status->prot = p->read(p, SP_INFRA, SP_ACK);
	status->prot1 = p->read(p, SP_INFRA, SP_ACK1);
	ret = sp_settled(p);
	if (!ret && ((status->power & 0x1f) != p->ctl ||
		    !!(status->ccif & SP_CCIF) != p->gated ||
		    !!(status->spm & BIT(1)) != (p->ctl == SP_ON) ||
		    !!(status->spm2 & BIT(1)) != (p->ctl == SP_ON) ||
		    ((status->prot & SP_CHANNELS) | (status->prot1 & BIT(18))) != p->prot))
		ret = -ESTALE;
fault:
	/* При открытом CCIF потеря подтверждения завершает право доступа
	 * этой транзакции, даже если следующий снимок снова выглядит штатно.
	 */
	if (ret && !p->gated) {
		p->blocked = true;
		return -EUCLEAN;
	}
	return ret;
}
#endif
