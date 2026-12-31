// SPDX-License-Identifier: GPL-2.0-only
/* Однократный снимок флагов без открытия /dev/watchdog и без MMIO. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/watchdog.h>

static int __init read_wdt_flags(void)
{
	struct watchdog_device *wdd;
	struct device *dev;
	const char *name;
	unsigned long status;
	int ret = -ENODEV;

	if (of_machine_is_compatible("xiaomi,miel"))
		name = "10007000.toprgu";
	else if (of_machine_is_compatible("linux,dummy-virt"))
		name = "7ff00000.toprgu";
	else
		return -ENODEV;

	dev = bus_find_device_by_name(&platform_bus_type, NULL, name);
	if (!dev)
		return -ENODEV;
	if (!device_trylock(dev)) {
		put_device(dev);
		return -EBUSY;
	}
	if (!dev->driver || strcmp(dev->driver->name, "mtk-wdt") ||
	    !of_device_is_compatible(dev->of_node, "mediatek,mt6785-wdt") ||
	    !of_property_read_bool(dev->of_node, "xiaomi,miel-v21-conn-reset"))
		goto out;

	/* В этой версии mtk_wdt_dev начинается с wdt_dev. */
	wdd = dev_get_drvdata(dev);
	if (!wdd || wdd->parent != dev || watchdog_get_drvdata(wdd) != wdd ||
	    !wdd->info || strcmp(wdd->info->identity, "mtk-wdt"))
		goto out;
	status = READ_ONCE(wdd->status);
	pr_info("WDT25 hw=%d active=%d nowayout=%d pause_worker=%d timeout=%u pretimeout=%u\n",
		test_bit(WDOG_HW_RUNNING, &status), test_bit(WDOG_ACTIVE, &status),
		test_bit(WDOG_NO_WAY_OUT, &status), test_bit(WDOG_NO_PING_ON_SUSPEND, &status),
		READ_ONCE(wdd->timeout), READ_ONCE(wdd->pretimeout));
	ret = 0;
out:
	device_unlock(dev);
	put_device(dev);
	return ret;
}

static void __exit read_wdt_exit(void) {}
module_init(read_wdt_flags);
module_exit(read_wdt_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel v25 read-only watchdog status");
