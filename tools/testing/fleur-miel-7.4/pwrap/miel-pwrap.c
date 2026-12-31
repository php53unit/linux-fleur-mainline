// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/of_address.h>
#include "board.h"
#include "miel-pwrap.h"

#define PWRAP 0x1000d000
static void __iomem *wrap;

static u32 wrap_read(u32 offset)
{
	return readl(wrap + offset);
}

static void wrap_write(u32 cmd, u32 offset)
{
	writel(cmd, wrap + offset);
}

#include "operations.h"
#include "wacs-view.h"
#include "auxout.h"
#include "native32.h"
#include "md1-rail411.h"
#include "pulse393.h"
#include "rails401.h"
#include "power-key.h"
#include "miel-rtc.h"
#include "miel-audio.h"
#include "wake24.h"
EXPORT_SYMBOL_GPL(miel_pwrap_view_begin);

/* Чтение параметра уже сериализовано ядром. Той же блокировкой
 * исключаем обращение к окну до завершения init и во время выгрузки. */
static bool xo_live;

static bool xo_permitted(void)
{
	const char *args, *mode;
	int len = 0, size = 0;

	if (!xo_live || !of_chosen || !is_miel() || of_machine_is_compatible("linux,dummy-virt") ||
	    !disabled("/consys@18002000") || !disabled("/sspm@10400000") ||
	    !disabled("/wifi@18000000") || !disabled("/btif@1100c000"))
		return false;
	args = of_get_property(of_chosen, "bootargs", &len);
	mode = of_get_property(of_chosen, "xiaomi,miel-v17-spm-diag", &size);
	return xo_identity(true, args, len, mode, size);
}

static int xo_get(char *buf, const struct kernel_param *kp)
{
	return xo_report(buf, "board");
}

static void miel_release(void)
{
	wk.ready = false;
	wk_stop();
	miel_audio_stop();
	miel_rtc_stop();
	power_stop();
	kernel_param_lock(THIS_MODULE);
	xo_live = false;
	kernel_param_unlock(THIS_MODULE);
	iounmap(wrap);
	release_mem_region(PWRAP, SZ_4K);
}

static int __init miel_init(void)
{
	struct device_node *np;
	struct resource res;
	int ret;

	if (!is_miel())
		return -ENODEV;
	np = of_find_node_by_path("/pwrap@1000d000");
	if (!np)
		return -ENODEV;
	ret = of_device_is_compatible(np, "mediatek,mt6781-pwrap") ?
		of_address_to_resource(np, 0, &res) : -ENODEV;
	of_node_put(np);
	if (ret || res.start != PWRAP || resource_size(&res) < SZ_4K)
		return -ENODEV;
	if (!request_mem_region(PWRAP, SZ_4K, "miel-pwrap"))
		return -EBUSY;
	wrap = ioremap(PWRAP, SZ_4K);
	if (!wrap) {
		release_mem_region(PWRAP, SZ_4K);
		return -ENOMEM;
	}
	ret = check_pmic();
	if (ret) {
		miel_release();
		return ret;
	}
	kernel_param_lock(THIS_MODULE);
	xo_live = true;
	kernel_param_unlock(THIS_MODULE);
	ret = power_start();
	if (ret)
		pr_warn("miel-pwrap: power key unavailable: %d\n", ret);
	ret = miel_rtc_start();
	if (ret)
		pr_warn("miel-pwrap: RTC unavailable: %d\n", ret);
	ret = miel_audio_start();
	if (ret)
		pr_warn("miel-pwrap: audio unavailable: %d\n", ret);
	wk.ready = power_input && miel_rtc_pdev;
	return 0;
}

EXPORT_SYMBOL_GPL(miel_pwrap_sd);
EXPORT_SYMBOL_GPL(miel_pwrap_calibration);
EXPORT_SYMBOL_GPL(miel_pwrap_sample);
EXPORT_SYMBOL_GPL(miel_pwrap_gauge);
EXPORT_SYMBOL_GPL(miel_pwrap_rail);
EXPORT_SYMBOL_GPL(miel_pwrap_radio);
EXPORT_SYMBOL_GPL(miel_pwrap_snapshot);
module_init(miel_init);
module_exit(miel_release);
MODULE_DESCRIPTION("Miel MT6366 shared PWRAP owner");
MODULE_LICENSE("GPL");
#include "power449.inc"
