// SPDX-License-Identifier: GPL-2.0-only
#include <linux/device.h>
#include <linux/clk.h>
#include <linux/err.h>
#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/smp.h>
#include "fleur-platform.h"

/* Поставщик встроенный и не может быть удалён после регистрации. */
static const struct fleur_ccci_platform_ops *platform_ops;
static bool util_ready;
static bool rf_ready;

int fleur_ccci_platform_register(const struct fleur_ccci_platform_ops *ops)
{
	if (!ops || !ops->early_validate || !ops->claim || !ops->release ||
	    !ops->pmic_setting_on ||
	    !ops->clock_flightmode || !ops->budget_init || !ops->budget_kick)
		return -EINVAL;
	if (!try_module_get(ops->owner))
		return -ENODEV;
	if (cmpxchg(&platform_ops, NULL, ops)) {
		module_put(ops->owner);
		return -EBUSY;
	}
	return 0;
}

bool fleur_ccci_platform_ready(void)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	/* До отображения памяти из тегов LK проверяем её принадлежность плате. */
	return ops && !ops->early_validate();
}

bool fleur_ccci_allow_disabled_node(void)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	return ops && ops->allow_disabled_node && !ops->early_validate();
}

struct clk *fleur_ccci_get_clock(struct device *dev, const char *name)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	struct clk *clk;

	if (!ops)
		return ERR_PTR(-EPROBE_DEFER);
	clk = ops->get_clock ? ops->get_clock(dev, name) : devm_clk_get(dev, name);
	/* NULL в clock API означает необязательные часы, здесь они обязательны. */
	return clk ?: ERR_PTR(-ENODEV);
}

void fleur_ccci_util_ready(void)
{
	WRITE_ONCE(util_ready, true);
}

bool fleur_ccci_util_is_ready(void)
{
	return READ_ONCE(util_ready);
}

static void fleur_ccci_release(void *data)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	ops->release(data);
}

int fleur_ccci_claim(struct device *dev)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	int ret;

	if (!ops || !fleur_ccci_util_is_ready())
		return -EPROBE_DEFER;
	ret = ops->claim(dev);
	if (ret)
		return ret;
	return devm_add_action_or_reset(dev, fleur_ccci_release, dev);
}

/* Вызываются только после успешного claim. */
void vmd1_pmic_setting_on(void)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	if (WARN_ON_ONCE(!ops))
		return;
	ops->pmic_setting_on();
}

void clk_buf_set_by_flightmode(bool on)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	if (WARN_ON_ONCE(!ops))
		return;
	ops->clock_flightmode(on);
}

void init_md_section_level(enum pbm_kicker kicker)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	if (WARN_ON_ONCE(!ops))
		return;
	ops->budget_init(kicker);
}

void kicker_pbm_by_md(enum pbm_kicker kicker, bool status)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	if (WARN_ON_ONCE(!ops))
		return;
	ops->budget_kick(kicker, status);
}

bool fleur_ccci_rf_ready(void)
{
	return READ_ONCE(rf_ready);
}

void fleur_ccci_rf_mark_ready(bool ready)
{
	WRITE_ONCE(rf_ready, ready);
}

EXPORT_SYMBOL_GPL(fleur_ccci_platform_register);
EXPORT_SYMBOL_GPL(fleur_ccci_platform_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_allow_disabled_node);
EXPORT_SYMBOL_GPL(fleur_ccci_get_clock);
EXPORT_SYMBOL_GPL(fleur_ccci_util_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_util_is_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_claim);
EXPORT_SYMBOL_GPL(fleur_ccci_rf_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_rf_mark_ready);
EXPORT_SYMBOL_GPL(vmd1_pmic_setting_on);
EXPORT_SYMBOL_GPL(clk_buf_set_by_flightmode);
EXPORT_SYMBOL_GPL(init_md_section_level);
EXPORT_SYMBOL_GPL(kicker_pbm_by_md);

#ifdef MODULE
static void __exit fleur_ownership_exit(void)
{
}
module_exit(fleur_ownership_exit);
#endif

MODULE_DESCRIPTION("Fleur CCCI platform ownership interface");
MODULE_LICENSE("GPL");
