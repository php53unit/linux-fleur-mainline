/* SPDX-License-Identifier: GPL-2.0-only */
/* Часть уже существующего владельца PWRAP. Второго отображения общих
 * регистров нет. Инициализация модуля не запускает опрос. */
#include <linux/platform_device.h>
#include <linux/delay.h>
#include "vcn18.h"
#include "../consys/slot-b.h"
#include "../consys/sequence.h"
#include "../consys/owner32.h"
#include "../consys/windows.h"
#include "../consys/mcu-reset.h"
#include "../scpsys/clocks.h"
#include "../consys/probe32.h"

#include "transport32.h"
#include "regulator44.h"

int miel_vcn18_commit44(bool on)
{
	return commit44(on);
}
EXPORT_SYMBOL_GPL(miel_vcn18_commit44);

struct real32 {
	struct cs_io io;
	struct device *dev;
	const struct miel_owner32 *o;
	struct regulator_dev vcn;
	void __iomem *base[CS_AREAS];
	struct rail32 rail;
	struct vote44 vote;
	bool guarded, fault, armed;
	unsigned int launches;
};
static DEFINE_MUTEX(lock32);
static bool stopped32;
static const struct regulator_desc desc32 = {
	.name = "miel-vcn18", .enable_reg = MT6358_LDO_VCN18_CON0,
	.enable_mask = BIT(0), .fixed_uV = 1800000, .n_voltages = 1,
};

static struct real32 *native32(struct cs_io *io)
{
	return container_of(io, struct real32, io);
}

static int evidence32(struct cs_io *io, struct cs_proof *p)
{
	struct real32 *n = native32(io);

	if (n->fault || n->o->epoch != io->generation || n->o->sp->blocked)
		return -EUCLEAN;
	/* reset12 принадлежит исходному состоянию даже во время WACS2. */
	if (reset_control_status(n->o->reset) != 1)
		return -ESTALE;
	return n->o->proof(n->dev, p);
}

static int profile32(struct real32 *n)
{
	static const u16 regs[] = { 0x040e, MT6358_SWCID, 0x1c5a, 0x1c60,
				    MT6358_VCN18_ANA_CON0 };
	u32 v[ARRAY_SIZE(regs)];
	int i;

	/* Для профиля применяем тот же запрет поздних ответов, что и для EN. */
	lockdep_assert_held(&wacs_lock);
	for (i = 0; i < ARRAY_SIZE(regs); i++)
		if (cs_permit(&n->io) || wacs_fetch(regs[i], &v[i]) || cs_permit(&n->io))
			return -EIO;
	if (v[0] != 0x5aa5 || v[1] != 0x6610)
		return -ENODEV;
	return (v[2] & 15) == 1 && !(v[3] & 14) && (v[4] & 0xf0f) == 0xc00 ? 0 : -EBUSY;
}

static int check40(struct cs_io *io)
{
	return profile32(native32(io));
}

static int gate32(struct cs_io *io, enum cs_gate g, bool on)
{
	struct real32 *n = native32(io);
	int ret;

	if (cs_permit(io))
		return -EUCLEAN;
	switch (g) {
	case CS_18:
		return request44(&n->vote, on);
	case CS_RST:
		return -EPERM;
	case CS_PINS:
		ret = n->o->pins(n->dev, on);
		break;
	default:
		return -EINVAL;
	}
	return ret || cs_permit(io) ? -EUCLEAN : 0;
}

static int sample32(struct cs_io *io, struct cs_status *a, struct cs_vcn *v)
{
	struct real32 *n = native32(io);
	struct sp_pair *p = n->o->sp;
	struct miel_supply supply;
	int ret = cs_permit(io);

	if (!ret)
		ret = n->o->pin_state(n->dev, a);
	if (!ret)
		ret = mcu_observe(n->o->reset, a);
	if (!ret)
		ret = miel_pwrap_snapshot(&supply);
	if (ret || sp_owned(p))
		return -EACCES;
	*v = (struct cs_vcn) {
		supply.request.vcn18, supply.request.vcn28,
		supply.request.vcn33_bt, supply.request.vcn33_wifi,
		supply.status18, supply.status28, supply.status33,
	};
	a->spm = p->read(p, SP_SPM, SP_STA);
	a->spm2 = p->read(p, SP_SPM, SP_STA2);
	a->power = p->read(p, SP_SPM, SP_CTL);
	a->prot = p->read(p, SP_INFRA, SP_ACK);
	a->prot1 = p->read(p, SP_INFRA, SP_ACK1);
	a->ccif = p->read(p, SP_INFRA, SP_CG_STA);
	if (a->spm == U32_MAX || a->spm2 == U32_MAX || a->power == U32_MAX ||
	    a->prot == U32_MAX || a->prot1 == U32_MAX || a->ccif == U32_MAX)
		return -EIO;
	return sp_owned(p) ?: cs_permit(io);
}

static int idle32(struct probe32 *p)
{
	struct real32 *n = native32(p->io);
	struct cs_status a;
	struct cs_vcn v;
	int ret;

	a = (struct cs_status) { .mode23 = U32_MAX, .mode24 = U32_MAX,
		.drive = U32_MAX, .gpio12_mode = U8_MAX, .gpio12_dir = U8_MAX,
		.gpio12_out = U8_MAX, .ext_ready = true };
	if (sample32(p->io, &a, &v) || p->sp->ctl != SP_OFF || p->sp->gated ||
	    p->sp->prot || ((a.spm | a.spm2) & BIT(1)) ||
	    (a.prot & SP_CHANNELS) != BIT(16) || !(a.prot1 & BIT(18)) ||
	    a.swrst != BIT(12) || a.gpio12_mode || a.gpio12_dir || a.gpio12_out ||
	    a.ext_ready || a.mode23 || a.mode24 || a.drive != 0x101 ||
	    memchr_inv(&v, 0, sizeof(v)))
		return -EBUSY;
	if (!mutex_trylock(&wacs_lock))
		return -EBUSY;
	ret = profile32(n);
	mutex_unlock(&wacs_lock);
	return ret;
}

static int protect32(struct probe32 *p, bool set)
{
	struct real32 *n = native32(p->io);

	return cs_permit(p->io) ?: n->o->protect_off(n->dev, set);
}

static int domain32(struct probe32 *p, bool on)
{
	if (!on)
		native32(p->io)->guarded = false;
	return cs_permit(p->io) ?: sp_domain(p->sp, on);
}

static bool live32(struct real32 *n)
{
	struct sp_pair *p = n->o->sp;

	return n->guarded && !cs_permit(&n->io) && !sp_settled(p) &&
	       p->ctl == SP_ON && !p->prot && n->o->hif_live(n->dev, n->io.generation);
}

static bool accessible32(struct probe32 *p)
{
	struct real32 *n = native32(p->io);

	return !n->armed && live32(n);
}

static int identify32(struct probe32 *p, struct cs_session *s)
{
	struct real32 *n = native32(p->io);
	int ret;

	if (cs_check(s) || sp_settled(p->sp) || p->sp->ctl != SP_ON || p->sp->prot)
		return -EUCLEAN;
	ret = n->o->hif_check(n->dev, n->io.generation);
	if (ret)
		return ret == -ENOLINK ? ret : -EUCLEAN;
	n->guarded = true;
	ret = cs_identity(s);
	return live32(n) ? ret : -EUCLEAN;
}

static void delay32(struct cs_io *io, u32 us)
{
	usleep_range(us, us + 50);
}

static u32 read32(struct cs_io *io, enum cs_area area, u32 off)
{
	struct real32 *n = native32(io);
	u32 word;

	if (!reg32_ok(area, off, false) || !live32(n))
		goto fault;
	word = readl(n->base[area] + off);
	if (word != U32_MAX && live32(n))
		return word;
fault:
	n->fault = true;
	return U32_MAX;
}

static void write32(struct cs_io *io, enum cs_area area, u32 off, u32 value)
{
	struct real32 *n = native32(io);

	if (!reg32_ok(area, off, true) || !live32(n))
		goto fault;
	if (area == CS_RF) {
		if (!cmd32(n->armed, n->launches, off, value))
			goto fault;
		if (n->armed)
			n->launches++;
		n->armed = !n->armed;
	}
	writel(value, n->base[area] + off);
	if (live32(n))
		return;
fault:
	n->fault = true;
}

static int maps32(struct real32 *n)
{
	struct device_node *np = n->dev->of_node;
	struct resource r[CS_AREAS];
	int i;

	if (of_property_count_strings(np, "reg-names") != CS_AREAS ||
	    of_property_count_u32_elems(np, "reg") != CS_AREAS * 4)
		return -ENODEV;
	for (i = 0; i < CS_AREAS; i++)
		if (of_property_match_string(np, "reg-names", windows32[i].name) != i ||
		    of_address_to_resource(np, i, &r[i]) ||
		    !window32_ok(i, r[i].start, resource_size(&r[i])))
			return -EINVAL;
	for (i = 0; i < CS_AREAS; i++) {
		n->base[i] = devm_ioremap_resource(n->dev, &r[i]);
		if (IS_ERR(n->base[i]))
			return PTR_ERR(n->base[i]);
	}
	return 0;
}

static bool board32(struct device *dev)
{
	const char *args;
	int len = 0;

	if (!dev || !of_chosen || !dev->of_node || !is_miel() ||
	    !of_device_is_available(dev->of_node) ||
	    !of_device_is_compatible(dev->of_node, "xiaomi,miel-v21-wifi-resources") ||
	    !of_property_present(of_chosen, "xiaomi,miel-v32-manual") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000") ||
	    !disabled("/consys@18002000") || of_machine_is_compatible("linux,dummy-virt"))
		return false;
	args = of_get_property(of_chosen, "bootargs", &len);
	return slot_b(args, len);
}

/* Только синхронный вызов из привязанного владельца с захваченным
 * устройством. Нет module_param, sysfs и запуска при загрузке. */
int miel_v32_probe(struct device *dev, const struct miel_owner32 *o, u16 *id)
{
	struct real32 *n;
	struct probe32 probe;
	void *group;
	int ret;

	(void)sp_register;
	(void)sp_unregister;
	(void)sp_sample;
	if (!id)
		return -EINVAL;
	*id = 0;
	if (!board32(dev) || !dev_get_platdata(dev) || !device_is_bound(dev) || !dev->driver ||
	    strcmp(dev->driver->name, "miel-wifi-resources") || !o || !o->epoch || !o->proof ||
	    !o->pins || !o->pin_state || !o->protect_off || !o->hif_check ||
	    !o->hif_live || IS_ERR_OR_NULL(o->reset) || IS_ERR_OR_NULL(o->sp) ||
	    !o->sp->read || !o->sp->write || !o->sp->delay || !o->sp->allowed)
		return -ENODEV;
	if (!mutex_trylock(&lock32))
		return -EBUSY;
	ret = -EUCLEAN;
	if (stopped32)
		goto out;
	ret = -ENOMEM;
	group = devres_open_group(dev, NULL, GFP_KERNEL);
	if (!group)
		goto out;
	n = devm_kzalloc(dev, sizeof(*n), GFP_KERNEL);
	if (!n)
		goto free;
	n->dev = dev;
	n->o = o;
	n->io = (struct cs_io) {
		.profile = CS_SHARED, .generation = o->epoch, .proof = evidence32,
		.sample = sample32, .gate = gate32, .wait = delay32,
		.read = read32, .write = write32,
	};
	ret = cs_permit(&n->io) ?: maps32(n);
	if (ret)
		goto free;
	n->vcn.desc = &desc32;
	n->rail.io = &n->io;
	n->rail.profile = check40;
	n->vcn.regmap = regmap_init(NULL, NULL, &n->rail, &map32);
	if (IS_ERR(n->vcn.regmap)) {
		ret = PTR_ERR(n->vcn.regmap);
		goto free;
	}
	n->vote = (struct vote44) {
		.rail = &n->rail, .backend = &n->vcn,
		.supply = regulator_get_optional(dev, "vcn18"),
	};
	if (IS_ERR(n->vote.supply)) {
		ret = PTR_ERR(n->vote.supply);
		regmap_exit(n->vcn.regmap);
		goto free;
	}
	probe = (struct probe32) {
		.inherited = true,
		.io = &n->io, .sp = o->sp, .idle = idle32, .protect = protect32,
		.domain = domain32, .identify = identify32, .accessible = accessible32,
	};
	if (!mutex_trylock(&o->sp->lock)) {
		ret = -EBUSY;
		regulator_put(n->vote.supply);
		regmap_exit(n->vcn.regmap);
		goto free;
	}
	ret = run32(&probe, id);
	mutex_unlock(&o->sp->lock);
	regmap_exit(n->vcn.regmap);
	/* При неподтверждённом выключении удерживаем ссылку до перезапуска. */
	if (!n->vote.voted)
		regulator_put(n->vote.supply);
	if (n->vote.voted || ret == -EUCLEAN || n->fault || n->io.locked || n->rail.held || n->rail.failed) {
		*id = 0;
		ret = -EUCLEAN;
		stopped32 = true;
		__module_get(THIS_MODULE);
		devres_close_group(dev, group);
		goto out;
	}
free:
	devres_release_group(dev, group);
out:
	mutex_unlock(&lock32);
	return ret;
}
EXPORT_SYMBOL_GPL(miel_v32_probe);
