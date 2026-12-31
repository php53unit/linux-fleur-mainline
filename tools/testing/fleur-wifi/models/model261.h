/* SPDX-License-Identifier: GPL-2.0 */
struct session261 {
	struct owner258 owner;
	int mode, result, publishes, removes, frees;
};

struct radio261 {
	struct session261 *session;
	struct ieee80211_channel channel;
	struct ieee80211_rate rates[4];
	struct ieee80211_supported_band band;
};

static void free261(void *data)
{
	struct wiphy *phy = data;
	struct radio261 *r = wiphy_priv(phy);

	r->session->frees++;
	wiphy_free(phy);
}

static void remove261(void *data)
{
	struct wiphy *phy = data;
	struct radio261 *r = wiphy_priv(phy);

	wiphy_unregister(phy);
	r->session->removes++;
}

static int attach261(struct platform_device *pdev, struct session261 *s)
{
	static const struct cfg80211_ops ops = {};
	struct wiphy *phy;
	struct radio261 *r;
	int rc = enter259(&s->owner, true);

	if (rc)
		return rc;
	phy = wiphy_new(&ops, sizeof(*r));
	if (!phy)
		return -ENOMEM;
	r = wiphy_priv(phy);
	r->session = s;
	rc = devm_add_action_or_reset(&pdev->dev, free261, phy);
	if (rc)
		return rc;
	/* Описание канала живёт до wiphy_free, в том числе при повторной привязке. */
	r->channel = (struct ieee80211_channel){
		.band = NL80211_BAND_2GHZ, .center_freq = 2412, .hw_value = 1,
		.flags = IEEE80211_CHAN_DISABLED,
	};
	r->rates[0].bitrate = 10;
	r->rates[1].bitrate = 20;
	r->rates[2].bitrate = 55;
	r->rates[3].bitrate = 110;
	r->band = (struct ieee80211_supported_band){
		.channels = &r->channel, .n_channels = 1,
		.bitrates = r->rates, .n_bitrates = ARRAY_SIZE(r->rates),
	};
	phy->interface_modes = BIT(NL80211_IFTYPE_STATION);
	phy->bands[NL80211_BAND_2GHZ] = &r->band;
	set_wiphy_dev(phy, &pdev->dev);
	if (s->mode == 2)
		return -EIO;
	rc = wiphy_register(phy);
	if (rc)
		return rc;
	s->publishes++;
	/* devres выполняет снятие регистрации до освобождения памяти. */
	rc = devm_add_action_or_reset(&pdev->dev, remove261, phy);
	if (rc)
		return rc;
	if (s->mode == 3)
		return -EIO;
	platform_set_drvdata(pdev, phy);
	return 0;
}

static int probe261(struct platform_device *pdev)
{
	struct session261 *s = dev_get_platdata(&pdev->dev);

	s->result = attach261(pdev, s);
	return s->result;
}

static int run261(void)
{
	struct platform_driver driver = {
		.probe = probe261,
		.driver = { .name = "fleur-test261", .probe_type = PROBE_FORCE_SYNCHRONOUS },
	};
	int i, rc = platform_driver_register(&driver);

	if (rc)
		return rc;
	for (i = 0; i < 5; i++) {
		struct session261 s = {
			.mode = i, .result = -ENODEV,
			.owner = { .epoch = 1, .exclusive = true, .empty = true,
				   .bus.exchange = exchange258 },
		};
		struct platform_device *pdev;
		struct wiphy *phy;
		bool bound;

		mutex_init(&s.owner.lock);
		rc = enter259(&s.owner, false);
		if (rc)
			break;
		if (i == 1)
			s.owner.epoch++;
		pdev = platform_device_alloc(driver.driver.name, PLATFORM_DEVID_NONE);
		if (!pdev) {
			rc = -ENOMEM;
			break;
		}
		pdev->dev.platform_data = &s;
		rc = platform_device_add(pdev);
		if (!rc && i == 4)
			rc = device_reprobe(&pdev->dev);
		device_lock(&pdev->dev);
		phy = platform_get_drvdata(pdev);
		bound = device_is_bound(&pdev->dev) && phy && phy->registered;
		device_unlock(&pdev->dev);
		if (device_is_registered(&pdev->dev))
			platform_device_del(pdev);
		pdev->dev.platform_data = NULL;
		platform_device_put(pdev);
		if (rc)
			break;
		printk(KERN_INFO "V261_PHY %d %d %d %d %d %d %d\n", i, s.result,
		       bound, s.publishes, s.removes, s.frees, s.owner.packets);
	}
	platform_driver_unregister(&driver);
	return rc;
}
