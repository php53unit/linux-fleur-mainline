/* SPDX-License-Identifier: GPL-2.0 */
struct state262 {
	bool pending, strict, bound;
	int callback_rc, calls, registration, probe;
};

static int probe262(struct platform_device *pdev)
{
	struct state262 *s = dev_get_platdata(&pdev->dev);

	/* Моделируем только ветку регистрации с уже сохранённым callback. */
	if (s->pending) {
		s->calls++;
		if (s->callback_rc)
			s->registration = -2;
		else
			s->pending = false;
	}
	/* Для сравнения тестовый вариант требует успешного вызова WLAN. */
	if (s->strict)
		s->probe = !s->calls ? -EAGAIN : s->registration ? -EIO : 0;
	return s->probe;
}

static int run262(void)
{
	struct platform_driver driver = {
		.probe = probe262,
		.driver = { .name = "fleur-test262", .probe_type = PROBE_FORCE_SYNCHRONOUS },
	};
	int i, rc = platform_driver_register(&driver);

	if (rc)
		return rc;
	for (i = 0; i < 6; i++) {
		struct state262 input = {
			.pending = i % 3 != 0, .callback_rc = i % 3 == 1 ? -1 : 0,
			.strict = i >= 3,
		};
		struct platform_device *pdev = platform_device_register_data(NULL,
			driver.driver.name, PLATFORM_DEVID_NONE, &input, sizeof(input));
		struct state262 *s;

		if (IS_ERR(pdev)) {
			rc = PTR_ERR(pdev);
			break;
		}
		device_lock(&pdev->dev);
		s = dev_get_platdata(&pdev->dev);
		s->bound = device_is_bound(&pdev->dev);
		printk(KERN_INFO "V262_WMT %d %d %d %d %d %d\n", i, s->calls,
		       s->registration, s->pending, s->probe, s->bound);
		device_unlock(&pdev->dev);
		platform_device_unregister(pdev);
	}
	platform_driver_unregister(&driver);
	return rc;
}
