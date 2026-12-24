// SPDX-License-Identifier: GPL-2.0-only
#include <linux/device.h>
#include <linux/clk.h>
#include <linux/err.h>
#include <linux/errno.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/pm_domain.h>
#include <linux/pm_runtime.h>
#include <linux/smp.h>
#include "fleur-platform.h"
#include "fleur-md1-pmic.h"
#include <mtk_clkbuf_ctl.h>
#include "include/pmic_api_buck.h"

/* Поставщик встроенный и не может быть удалён после регистрации. */
static const struct fleur_ccci_platform_ops *platform_ops;
static bool util_ready;
static bool rf_ready;

int fleur_ccci_platform_register(const struct fleur_ccci_platform_ops *ops)
{
	if (!ops || !ops->early_validate || !ops->claim || !ops->release ||
	    !ops->md1_is_off ||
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
	clk = ops->get_clock ? ops->get_clock(dev, name) : fleur_md1_get_gate(dev, name);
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

/* Один MD1. При ошибке остановки ресурсы остаются захваченными. */
static DEFINE_MUTEX(md1_lock);
static struct device *md1_owner;
static struct device *md1_domain;
static bool md1_powered;
static bool md1_faulted;

static void fleur_ccci_release(void *data)
{
	struct device *dev = data;
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);

	mutex_lock(&md1_lock);
	if (md1_owner != dev || md1_powered || md1_faulted ||
	    ops->md1_is_off(dev) != 1) {
		dev_err(dev, "MD1 ownership retained after unconfirmed stop\n");
		mutex_unlock(&md1_lock);
		return;
	}
	if (fleur_md1_pmic_release()) {
		md1_faulted = true;
		dev_err(dev, "MD1 PMIC ownership retained after restore failure\n");
		mutex_unlock(&md1_lock);
		return;
	}
	pm_runtime_disable(md1_domain);
	if (pm_genpd_remove_device(md1_domain)) {
		md1_faulted = true;
		dev_err(dev, "cannot detach MD1 power domain\n");
		mutex_unlock(&md1_lock);
		return;
	}
	root_device_unregister(md1_domain);
	md1_domain = NULL;
	md1_owner = NULL;
	ops->release(dev);
	fleur_ccci_memory_release(dev);
	put_device(dev);
	mutex_unlock(&md1_lock);
}

int fleur_ccci_claim(struct device *dev)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	struct of_phandle_args args;
	struct device *domain;
	int ret;

	if (!ops || !fleur_ccci_util_is_ready())
		return -EPROBE_DEFER;
	ret = of_parse_phandle_with_args(dev->of_node, "mediatek,md1-power-domain",
					 "#power-domain-cells", 0, &args);
	if (ret)
		return ret;
	mutex_lock(&md1_lock);
	if (md1_owner) {
		ret = -EBUSY;
		goto out_node;
	}
	ret = fleur_ccci_memory_claim(dev);
	if (ret)
		goto out_node;
	ret = ops->claim(dev);
	if (ret) {
		fleur_ccci_memory_release(dev);
		goto out_node;
	}
	ret = ops->md1_is_off(dev);
	if (ret != 1) {
		/* После claim нельзя отдавать ресурсы без подтверждения остановки. */
		md1_owner = get_device(dev);
		md1_faulted = true;
		dev_err(dev, "MD1 ownership retained: stop not confirmed\n");
		ret = ret < 0 ? ret : -EBUSY;
		goto out_node;
	}
	ret = fleur_md1_pmic_acquire(dev);
	if (ret)
		goto out_release;
	domain = root_device_register("fleur-md1-power");
	if (IS_ERR(domain)) {
		ret = PTR_ERR(domain);
		goto out_release;
	}
	ret = of_genpd_add_device(&args, domain);
	if (ret) {
		root_device_unregister(domain);
		goto out_release;
	}
	pm_runtime_enable(domain);
	md1_domain = domain;
	md1_owner = get_device(dev);
	md1_powered = false;
	md1_faulted = false;
	mutex_unlock(&md1_lock);
	of_node_put(args.np);
	return devm_add_action_or_reset(dev, fleur_ccci_release, dev);

out_release:
	fleur_md1_pmic_release();
	ops->release(dev);
	fleur_ccci_memory_release(dev);
out_node:
	mutex_unlock(&md1_lock);
	of_node_put(args.np);
	return ret;
}

int fleur_ccci_md1_power_on(struct device *dev)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	int ret;

	mutex_lock(&md1_lock);
	if (dev != md1_owner || !md1_domain || md1_faulted) {
		ret = -EPERM;
		goto out;
	}
	if (md1_powered) {
		ret = -EBUSY;
		goto out;
	}
	ret = pm_runtime_resume_and_get(md1_domain);
	if (ret < 0) {
		/* Ошибка genpd не гарантирует, что питание осталось выключенным. */
		if (ops->md1_is_off(dev) != 1)
			md1_faulted = true;
		goto out;
	}
	md1_powered = true;
	ret = 0;
out:
	mutex_unlock(&md1_lock);
	return ret;
}

int fleur_ccci_md1_power_off(struct device *dev)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	int ret;

	mutex_lock(&md1_lock);
	if (dev != md1_owner || !md1_domain || md1_faulted) {
		ret = -EPERM;
		goto out;
	}
	if (!md1_powered) {
		ret = ops->md1_is_off(dev) == 1 ? 0 : -EBUSY;
		goto out;
	}
	ret = pm_runtime_put_sync_suspend(md1_domain);
	if (ret < 0 || ops->md1_is_off(dev) != 1) {
		md1_faulted = true;
		ret = ret < 0 ? ret : -EIO;
		goto out;
	}
	md1_powered = false;
	ret = 0;
out:
	mutex_unlock(&md1_lock);
	return ret;
}

int fleur_ccci_pmic_prepare(struct device *dev)
{
	const struct fleur_ccci_platform_ops *ops = smp_load_acquire(&platform_ops);
	int ret;

	mutex_lock(&md1_lock);
	if (!ops || dev != md1_owner || !md1_domain || md1_powered || md1_faulted)
		ret = -EPERM;
	else if (ops->md1_is_off(dev) != 1)
		ret = -EBUSY;
	else {
		ret = fleur_md1_pmic_prepare();
		if (ret)
			md1_faulted = true;
	}
	mutex_unlock(&md1_lock);
	return ret;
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
EXPORT_SYMBOL_GPL(fleur_ccci_md1_power_on);
EXPORT_SYMBOL_GPL(fleur_ccci_md1_power_off);
EXPORT_SYMBOL_GPL(fleur_ccci_rf_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_rf_mark_ready);
EXPORT_SYMBOL_GPL(fleur_ccci_pmic_prepare);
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
