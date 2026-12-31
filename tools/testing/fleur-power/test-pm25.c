// SPDX-License-Identifier: GPL-2.0-only
/* Только для QEMU virt. На MT6781 загрузка модуля запрещена. */
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_domain.h>
#include <linux/suspend.h>
#include <linux/syscore_ops.h>

/* Только в госте: анализируем слова модели вне памяти, отданной Linux. */
static void __iomem *wdt_regs;

static void pm25_report_wdt(const char *stage)
{
	if (wdt_regs)
		pr_info("WDT25 %s mode=%08x length=%08x\n", stage,
			readl(wdt_regs), readl(wdt_regs + 4));
}

static bool fail_late;
static bool hold_dis = true;
module_param(hold_dis, bool, 0400);
static unsigned int entered;
module_param(fail_late, bool, 0600);
module_param(entered, uint, 0400);

/* Даже при неверном pm_test не вызываем прошивку. */
static int pm25_enter(suspend_state_t state)
{
	entered++;
	return -EOPNOTSUPP;
}

static const struct platform_suspend_ops pm25_platform = {
	.valid = suspend_valid_only_mem,
	.enter = pm25_enter,
};

static void pm25_complete(struct device *dev)
{
	pm25_report_wdt("complete");
}

static int pm25_suspend(struct device *dev)
{
	pr_info("PM25_DEVICE suspend\n");
	return 0;
}

static int pm25_late(struct device *dev)
{
	pm25_report_wdt("late");
	pr_info("PM25_DEVICE late\n");
	return fail_late ? -EIO : 0;
}

static int pm25_noirq(struct device *dev)
{
	pr_info("PM25_DEVICE noirq\n");
	return 0;
}

static int pm25_resume_noirq(struct device *dev)
{
	pr_info("PM25_DEVICE resume_noirq\n");
	return 0;
}

static int pm25_early(struct device *dev)
{
	pr_info("PM25_DEVICE early\n");
	return 0;
}

static int pm25_resume(struct device *dev)
{
	pr_info("PM25_DEVICE resume\n");
	return 0;
}

static const struct dev_pm_ops pm25_pm = {
	.complete = pm25_complete,
	.suspend = pm25_suspend,
	.suspend_late = pm25_late,
	.suspend_noirq = pm25_noirq,
	.resume_noirq = pm25_resume_noirq,
	.resume_early = pm25_early,
	.resume = pm25_resume,
};

/* Ошибка домена в noirq может не дойти до suspend_stats. */
static int pm25_power_off(struct generic_pm_domain *domain)
{
	pr_info("PM25_DIS_TIMEOUT\n");
	return -ETIMEDOUT;
}

static struct generic_pm_domain pm25_dis = {
	.name = "fleur-pm25-dis",
	.power_off = pm25_power_off,
};

static int pm25_probe(struct platform_device *pdev)
{
	int ret;

	if (hold_dis)
		pm25_dis.flags |= GENPD_FLAG_ALWAYS_ON;
	ret = pm_genpd_init(&pm25_dis, NULL, false);
	if (ret)
		return ret;
	ret = pm_genpd_add_device(&pm25_dis, &pdev->dev);
	if (ret)
		pm_genpd_remove(&pm25_dis);
	return ret;
}

static struct platform_driver pm25_driver = {
	.driver = { .name = "fleur-pm25", .pm = &pm25_pm },
	.probe = pm25_probe,
};

static int pm25_core_suspend(void *data)
{
	pm25_report_wdt("syscore");
	pr_info("PM25_DEVICE syscore_suspend\n");
	return num_online_cpus() == 1 && irqs_disabled() ? 0 : -EINVAL;
}

static void pm25_core_resume(void *data)
{
	pr_info("PM25_DEVICE syscore_resume\n");
}

static const struct syscore_ops pm25_core_ops = {
	.suspend = pm25_core_suspend,
	.resume = pm25_core_resume,
};
static struct syscore pm25_core = { .ops = &pm25_core_ops };

static int __init pm25_init(void)
{
	struct platform_device *pdev;
	int ret;

	if (!IS_ENABLED(CONFIG_PM_SLEEP_DEBUG) ||
	    !of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	if (of_property_read_bool(of_root, "fleur,wdt25-test")) {
		wdt_regs = ioremap(0x7ff00000, 0x1000);
		if (!wdt_regs)
			return -ENOMEM;
		pm25_report_wdt("initial");
	}
	ret = platform_driver_register(&pm25_driver);
	if (ret)
		return ret;
	pdev = platform_device_register_simple("fleur-pm25", -1, NULL, 0);
	if (IS_ERR(pdev)) {
		platform_driver_unregister(&pm25_driver);
		return PTR_ERR(pdev);
	}
	/* Срок жизни таблицы операций совпадает с жизнью гостя. */
	register_syscore(&pm25_core);
	suspend_set_ops(&pm25_platform);
	return 0;
}
module_init(pm25_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur v25 suspend test callbacks for QEMU virt only");
