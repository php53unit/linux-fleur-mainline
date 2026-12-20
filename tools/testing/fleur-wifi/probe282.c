// SPDX-License-Identifier: GPL-2.0
#define TEST282
#include "probe281.c"
#include <linux/workqueue.h>

static DEFINE_MUTEX(lock46);
static struct task_struct *caller48, *restore_task50;
static struct {
	bool held, blocked, backend;
} owner46 = { .backend = true };
static int checks, inject;

static int stable46(bool on)
{
	if (on != state)
		return -EUCLEAN;
	/* Чужой запрос сразу после последней проверки перед enable. */
	if (!on && ++checks == 2 && inject)
		state = 1;
	return 0;
}

static int open50(struct device *dev) { return -EACCES; }
static void close50(void) {}
#define miel_vcn18_commit44 start281
#include "restore47.h"

static int __init probe282_init(void)
{
	struct regulator_init_data init = {
		.constraints = { .min_uV = 1800000, .max_uV = 1800000,
			.valid_ops_mask = REGULATOR_CHANGE_STATUS },
	};
	struct regulator_config cfg = { .init_data = &init, .driver_data = start281 };
	struct regulator_dev *rdev;
	struct device *dev;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	dev = root_device_register("virt282");
	if (IS_ERR(dev))
		return PTR_ERR(dev);
	cfg.dev = dev;
	rdev = regulator_register(dev, &desc281, &cfg);
	if (IS_ERR(rdev)) {
		root_device_unregister(dev);
		return PTR_ERR(rdev);
	}
	for (inject = 0; inject < 2; inject++) {
		struct restore47 r = {};
		int rc;

		mutex_init(&r.lock);
		INIT_DELAYED_WORK_ONSTACK(&r.work, restore47_work);
		checks = state = starts = stops = 0;
		rc = start47(dev, &r);
		flush_delayed_work(&r.work);
		destroy_delayed_work_on_stack(&r.work);
		pr_info("PROBE282 inject=%d start=%d enables=%d disables=%d restore=%d blocked=%d state=%d\n",
			inject, rc, starts, stops, r.result, r.blocked, state);
	}
	regulator_unregister(rdev);
	root_device_unregister(dev);
	return -ENODEV;
}
module_init(probe282_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt exclusive supply test");
