// SPDX-License-Identifier: GPL-2.0-only
/* Повторяем probe MD1 после загрузки общего владельца PWRAP. */
#include <linux/device.h>
#include <linux/module.h>
#include <linux/notifier.h>
#include <linux/of.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/string.h>
#include <linux/workqueue.h>
#include "fleur-pwrap-ready.h"
#include "fleur-platform.h"

static void fleur_pwrap_attach(struct work_struct *work)
{
	struct device_node *node;
	struct platform_device *pdev;

	if (!fleur_ccci_platform_ready())
		return;
	node = of_find_compatible_node(NULL, NULL, "mediatek,mddriver");
	if (!node)
		return;
	pdev = of_find_device_by_node(node);
	of_node_put(node);
	if (!pdev)
		return;
	/* device_attach не отвязывает уже работающий драйвер. */
	if (device_attach(&pdev->dev) < 0)
		dev_warn(&pdev->dev, "MD1 probe after PWRAP load failed\n");
	put_device(&pdev->dev);
}

static DECLARE_WORK(fleur_pwrap_work, fleur_pwrap_attach);

static int fleur_pwrap_notify(struct notifier_block *nb, unsigned long state,
			      void *data)
{
	struct module *mod = data;

	if (state == MODULE_STATE_LIVE && !strcmp(module_name(mod), "miel_pwrap"))
		schedule_work(&fleur_pwrap_work);
	return NOTIFY_DONE;
}

static struct notifier_block fleur_pwrap_notifier = {
	.notifier_call = fleur_pwrap_notify,
};

int fleur_pwrap_watch_start(void)
{
	return register_module_notifier(&fleur_pwrap_notifier);
}

void fleur_pwrap_watch_stop(void)
{
	unregister_module_notifier(&fleur_pwrap_notifier);
	cancel_work_sync(&fleur_pwrap_work);
}
