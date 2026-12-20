#include <linux/firmware.h>
#include <net/cfg80211.h>

static int run225(void)
{
	static const struct cfg80211_ops ops = {};
	const struct firmware *fw;
	struct device *dev;
	struct wiphy *phy;
	int ret;

	/* Не регистрируем радио и не связываем его с оборудованием. */
	phy = wiphy_new(&ops, 0);
	if (!phy)
		return -ENOMEM;
	wiphy_free(phy);

	dev = root_device_register("fleur-lab225");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	ret = request_firmware_direct(&fw, "fleur-lab225/missing.bin", dev);
	if (!ret)
		release_firmware(fw);
	root_device_unregister(dev);
	if (ret != -ENOENT)
		return ret ?: -EEXIST;
	printk(KERN_INFO "V225_API wiphy=allocated_freed missing=%d\n", ret);
	return 0;
}
