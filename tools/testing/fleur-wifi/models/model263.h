/* SPDX-License-Identifier: GPL-2.0 */
struct session263 {
	struct session261 radio;
	struct platform_device *pdev;
	struct work_struct work;
	struct completion started, reply;
	struct mutex lock;
	u64 generation;
	int result, mode;
	bool closing;
};

static void callback263(struct work_struct *work)
{
	struct session263 *s = container_of(work, struct session263, work);
	void *group;

	complete(&s->started);
	if (!wait_for_completion_timeout(&s->reply, msecs_to_jiffies(3000))) {
		s->result = -ETIMEDOUT;
		return;
	}
	guard(mutex)(&s->lock);
	if (s->closing) {
		s->result = -ESHUTDOWN;
		return;
	}
	if (s->generation != s->radio.owner.epoch) {
		s->result = -ESTALE;
		return;
	}
	if (s->mode == 1) {
		s->result = -EIO;
		return;
	}
	/* После успешного probe ядро не откатит ресурсы при отказе callback. */
	group = devres_open_group(&s->pdev->dev, NULL, GFP_KERNEL);
	if (!group) {
		s->result = -ENOMEM;
		return;
	}
	s->result = attach261(s->pdev, &s->radio);
	if (s->result)
		devres_release_group(&s->pdev->dev, group);
	else
		devres_remove_group(&s->pdev->dev, group);
}

static int probe263(struct platform_device *pdev)
{
	struct session263 *s = dev_get_platdata(&pdev->dev);

	s->pdev = pdev;
	s->generation = s->radio.owner.epoch;
	return schedule_work(&s->work) ? 0 : -EBUSY;
}

static void remove263(struct platform_device *pdev)
{
	struct session263 *s = dev_get_platdata(&pdev->dev);

	/* Закрываем вход до освобождения ресурсов, ждём без блокировки сеанса. */
	mutex_lock(&s->lock);
	s->closing = true;
	mutex_unlock(&s->lock);
	complete(&s->reply);
	cancel_work_sync(&s->work);
	platform_set_drvdata(pdev, NULL);
}

static int run263(void)
{
	struct platform_driver driver = {
		.probe = probe263, .remove = remove263,
		.driver = { .name = "fleur-test263", .probe_type = PROBE_FORCE_SYNCHRONOUS },
	};
	int i, rc = platform_driver_register(&driver);

	if (rc)
		return rc;
	for (i = 0; i < 5; i++) {
		struct session263 s = {
			.mode = i, .result = -EINPROGRESS,
			.radio.owner = { .epoch = 1, .exclusive = true, .empty = true,
					 .bus.exchange = exchange258 },
		};
		struct platform_device *pdev;
		int waiting = 0, visible = 0;

		mutex_init(&s.radio.owner.lock);
		mutex_init(&s.lock);
		rc = enter259(&s.radio.owner, false);
		if (rc)
			break;
		pdev = platform_device_alloc(driver.driver.name, PLATFORM_DEVID_NONE);
		if (!pdev) {
			rc = -ENOMEM;
			break;
		}
		init_completion(&s.started);
		init_completion(&s.reply);
		INIT_WORK_ONSTACK(&s.work, callback263);
		pdev->dev.platform_data = &s;
		rc = platform_device_add(pdev);
		if (!rc && !wait_for_completion_timeout(&s.started, msecs_to_jiffies(2000)))
			rc = -ETIME;
		if (!rc) {
			device_lock(&pdev->dev);
			waiting = device_is_bound(&pdev->dev) && !platform_get_drvdata(pdev);
			device_unlock(&pdev->dev);
			if (i == 2)
				s.radio.owner.epoch++;
			if (i == 4)
				s.radio.mode = 3;
			if (i != 3) {
				complete(&s.reply);
				flush_work(&s.work);
				visible = s.radio.publishes - s.radio.removes;
			}
		}
		if (device_is_registered(&pdev->dev))
			platform_device_del(pdev);
		pdev->dev.platform_data = NULL;
		platform_device_put(pdev);
		destroy_work_on_stack(&s.work);
		if (rc)
			break;
		printk(KERN_INFO "V263_WAIT %d %d %d %d %d %d %d %d\n",
		       i, waiting, s.result, visible, s.radio.publishes, s.radio.removes,
		       s.radio.frees, s.radio.owner.packets);
	}
	platform_driver_unregister(&driver);
	return rc;
}
