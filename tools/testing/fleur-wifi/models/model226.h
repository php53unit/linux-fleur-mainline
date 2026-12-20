#include "model243.h"
#include "model228.h"
#include "model227.h"
#include <linux/platform_device.h>
#include <net/cfg80211.h>

static unsigned int probes226, removes226, frees226;

static void free226(void *data)
{
	wiphy_free(data);
	frees226++;
}

static int probe226(struct platform_device *pdev)
{
	static const struct cfg80211_ops ops = {};
	struct wiphy *phy;
	int ret;

	probes226++;
	/* Проверяем только описание IRQ. Линию не запрашиваем. */
	if (!platform_get_resource(pdev, IORESOURCE_IRQ, 0))
		return -ENODEV;
	phy = wiphy_new(&ops, 0);
	if (!phy)
		return -ENOMEM;
	ret = devm_add_action_or_reset(&pdev->dev, free226, phy);
	if (ret)
		return ret;
	set_wiphy_dev(phy, &pdev->dev);
	if (probes226 == 2) {
		ret = run243(&pdev->dev);
		if (ret)
			return ret;
	}
	if (dev_get_platdata(&pdev->dev)) {
		ret = load227(&pdev->dev, dev_get_platdata(&pdev->dev));
		if (ret)
			return ret;
	}
	platform_set_drvdata(pdev, phy);
	return 0;
}

static void remove226(struct platform_device *pdev)
{
	platform_set_drvdata(pdev, NULL);
	removes226++;
}

static struct platform_driver driver226 = {
	.probe = probe226,
	.remove = remove226,
	.driver = {
		.name = "fleur-lab226",
		.probe_type = PROBE_FORCE_SYNCHRONOUS,
	},
};

static int run226(void)
{
	const struct resource irq = DEFINE_RES_IRQ(123);
	int i, ret = platform_driver_register(&driver226);

	if (ret)
		return ret;
	for (i = 0; i < 3; i++) {
		struct platform_device *pdev;
		bool bound;

		/* Регистрация устройства может пройти даже при отказе probe. */
		pdev = platform_device_register_simple(driver226.driver.name,
				PLATFORM_DEVID_NONE, i ? &irq : NULL, i ? 1 : 0);
		if (IS_ERR(pdev)) {
			ret = PTR_ERR(pdev);
			break;
		}
		device_lock(&pdev->dev);
		bound = device_is_bound(&pdev->dev) && platform_get_drvdata(pdev);
		device_unlock(&pdev->dev);
		platform_device_unregister(pdev);
		printk(KERN_INFO "V226_PLATFORM %d %u %u %u %u\n",
		       i, probes226, bound, removes226, frees226);
	}
	if (!ret)
		ret = run227(driver226.driver.name, &irq, &frees226, &removes226);
	if (!ret)
		ret = run228();
	platform_driver_unregister(&driver226);
	return ret;
}
