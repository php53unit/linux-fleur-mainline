/*
 * Copyright (C) 2015 MediaTek Inc.
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License version 2 as
 * published by the Free Software Foundation.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU General Public License for more details.
 */

#include "fleur-ccci-init.h"
#include <linux/module.h>
#include <linux/device.h>
#include <linux/fs.h>
#include <linux/cdev.h>
#include <linux/interrupt.h>
#include <linux/spinlock.h>
#include <linux/uaccess.h>
#include <linux/mm.h>
#include <linux/kfifo.h>

#include <linux/firmware.h>
#include <linux/syscalls.h>
#include <linux/uaccess.h>
#include <linux/platform_device.h>
#include <linux/proc_fs.h>
#include <linux/seq_file.h>
#include <linux/of.h>
#ifdef CONFIG_OF
#include <linux/of_fdt.h>
#endif
#include <asm/setup.h>
#include <linux/atomic.h>

#include "ccci_util_lib_main.h"
#include "fleur-platform.h"

int __init fleur_ccci_util_init(void)
{
	if (!fleur_ccci_platform_ready()) {
#ifdef MODULE
		return -EOPNOTSUPP;
#else
		return 0;
#endif
	}

	/* Сначала проверяем LK и резерв, до регистрации глобальных объектов. */
	if (ccci_util_fo_init() || !get_modem_is_enabled(MD_SYS1))
		return -ENODEV;
	ccci_log_init();
	if (ccci_common_sysfs_init())
		return -EINVAL;
	ccci_timer_for_md_init();
	ccci_util_broadcast_init();
#ifdef CONFIG_MTK_CCCI_SIB_DUMP
	ccci_sib_init();
#endif

	fleur_ccci_util_ready();
	return 0;
}


MODULE_DESCRIPTION("MTK CCCI UTIL Driver");
MODULE_LICENSE("GPL");
