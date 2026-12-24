// SPDX-License-Identifier: GPL-2.0-only
/* Тест загрузки аппаратных модулей на virt. Любая попытка включить
 * питание является ошибкой теста. В boot_b этот модуль не поставляется. */
#include <linux/module.h>
#include <linux/of.h>
#include "miel-pwrap.h"
#include "view.h"
#include "pulse393-api.h"
#include "rails401-api.h"

#define DENY407(fn, arg) \
	int fn(arg) { pr_err("V407_UNEXPECTED_POWER " #fn "\n"); return -EPERM; } \
	EXPORT_SYMBOL_GPL(fn)

DENY407(miel_pwrap_snapshot, struct miel_supply *s);
DENY407(miel_infra_view_begin, struct miel_view *v);
DENY407(miel_pwrap_rails401_profile, struct rails401_profile *p);
DENY407(miel_pwrap_vcn393_switch, bool on);
DENY407(miel_pwrap_vcn28_switch, bool on);
DENY407(miel_pwrap_vcn33_switch, bool on);

static int __init refuse407_init(void)
{
	return of_machine_is_compatible("linux,dummy-virt") &&
		!of_machine_is_compatible("mediatek,mt6781") ? 0 : -ENODEV;
}
module_init(refuse407_init);
MODULE_DESCRIPTION("Fleur QEMU power rejection fixture");
MODULE_LICENSE("GPL");
