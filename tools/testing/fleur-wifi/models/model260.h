/* SPDX-License-Identifier: GPL-2.0 */
static struct owner258 owner260;
static int probe_rc260;

static int probe260(struct platform_device *pdev)
{
	probe_rc260 = enter259(&owner260, true);
	if (!probe_rc260)
		platform_set_drvdata(pdev, &owner260);
	return probe_rc260;
}

static int case260(int mode)
{
	static const struct cfg80211_ops ops = {};
	struct platform_driver driver = {
		.probe = probe260,
		.driver = { .name = "fleur-test260", .probe_type = PROBE_FORCE_SYNCHRONOUS },
	};
	struct ieee80211_channel channel = {
		.band = NL80211_BAND_2GHZ, .center_freq = 2412, .hw_value = 1,
		.flags = IEEE80211_CHAN_DISABLED,
	};
	struct ieee80211_rate rates[] = {
		{ .bitrate = 10 }, { .bitrate = 20 }, { .bitrate = 55 }, { .bitrate = 110 },
	};
	struct ieee80211_supported_band band = {
		.channels = &channel, .n_channels = 1, .bitrates = rates, .n_bitrates = ARRAY_SIZE(rates),
	};
	struct platform_device *pdev;
	struct wiphy *phy;
	int rc, bound, published;

	owner260 = (struct owner258){
		.epoch = 1, .empty = true, .exclusive = true, .bus.exchange = exchange258,
	};
	mutex_init(&owner260.lock);
	rc = enter259(&owner260, false);
	if (rc)
		return rc;
	pdev = platform_device_register_simple(driver.driver.name, PLATFORM_DEVID_NONE, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	phy = wiphy_new(&ops, 0);
	if (!phy) {
		rc = -ENOMEM;
		goto device;
	}
	/* Только объект cfg80211, без сетевого интерфейса и операций радио. */
	phy->interface_modes = BIT(NL80211_IFTYPE_STATION);
	phy->bands[NL80211_BAND_2GHZ] = &band;
	set_wiphy_dev(phy, &pdev->dev);
	rc = wiphy_register(phy);
	if (rc)
		goto free;
	if (mode == 1)
		owner260.epoch++;
	if (mode == 2)
		owner260.live.apc[1] ^= 1;
	probe_rc260 = -ENODEV;
	rc = platform_driver_register(&driver);
	if (rc)
		goto unpublish;
	device_lock(&pdev->dev);
	bound = device_is_bound(&pdev->dev) && platform_get_drvdata(pdev) == &owner260;
	device_unlock(&pdev->dev);
	published = phy->registered;
	platform_driver_unregister(&driver);
unpublish:
	wiphy_unregister(phy);
	if (!rc)
		printk(KERN_INFO "V260_BIND %d %d %d %d %d %d %d\n", mode, rc,
		       probe_rc260, bound, published, phy->registered, owner260.packets);
free:
	wiphy_free(phy);
device:
	platform_device_unregister(pdev);
	return rc;
}

static int run260(void)
{
	return case260(0) || case260(1) || case260(2);
}
