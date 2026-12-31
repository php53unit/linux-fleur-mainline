// SPDX-License-Identifier: GPL-2.0-only
/* CCCI запускается целиком после регистрации поставщиков платы. */
#include <linux/errno.h>
#include <linux/init.h>
#include <linux/printk.h>
#include "fleur-platform.h"
#include "fleur-ccci-init.h"

static int __init fleur_ccci_start(void)
{
	int ret;

	/* Частичная регистрация без поставщика не позволяет запустить MD1. */
	if (!fleur_ccci_platform_ready()) {
		pr_info("fleur-ccci: platform provider unavailable, startup skipped\n");
		return 0;
	}

	ret = fleur_ccci_init();
	if (ret)
		goto failed;
	ret = fleur_ccci_util_init();
	if (ret)
		goto failed;
	if (!fleur_ccci_util_is_ready()) {
		ret = -ENODEV;
		goto failed;
	}
	ret = fleur_ccci_auxadc_init();
	if (ret)
		goto failed;
	ret = fleur_modem_cd_init();
	if (ret)
		goto failed;
	return 0;

failed:
	/* Повторный запуск после частичной регистрации пока не поддерживается. */
	pr_err("fleur-ccci: initialization failed: %d\n", ret);
	return ret;
}
late_initcall_sync(fleur_ccci_start);
