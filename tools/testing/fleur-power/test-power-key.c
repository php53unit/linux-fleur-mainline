// SPDX-License-Identifier: GPL-2.0
/* Проверяем реальный обработчик на управляемом состоянии входа PMIC. */
#include <linux/module.h>
#include <linux/mfd/mt6358/registers.h>
#include <linux/mutex.h>
#include <linux/input.h>

static DEFINE_MUTEX(wacs_lock);
static int sample = BIT(1);

static int pmic_read(u16 reg, u16 *status)
{
	int value = READ_ONCE(sample);

	lockdep_assert_held(&wacs_lock);
	if (reg != MT6358_TOPSTATUS)
		return -EINVAL;
	if (value < 0)
		return value;
	*status = value;
	return 0;
}

#include "power-key.h"

static unsigned int presses, releases;
static struct input_handle key_handle;

static void key_event(struct input_handle *handle, unsigned int type,
		      unsigned int code, int value)
{
	if (type != EV_KEY || code != KEY_POWER)
		return;
	if (value == 1)
		presses++;
	if (value == 0)
		releases++;
}

static int key_connect(struct input_handler *handler, struct input_dev *dev,
		       const struct input_device_id *id)
{
	int ret;

	if (!dev->phys || strcmp(dev->phys, "miel-pwrap/input0"))
		return -ENODEV;
	key_handle.dev = dev;
	key_handle.handler = handler;
	key_handle.name = "miel-key-test";
	ret = input_register_handle(&key_handle);
	if (ret)
		return ret;
	ret = input_open_device(&key_handle);
	if (ret)
		input_unregister_handle(&key_handle);
	return ret;
}

static void key_disconnect(struct input_handle *handle)
{
	input_close_device(handle);
	input_unregister_handle(handle);
}

static const struct input_device_id key_ids[] = {
	{ .flags = INPUT_DEVICE_ID_MATCH_KEYBIT,
	  .keybit = { [BIT_WORD(KEY_POWER)] = BIT_MASK(KEY_POWER) } },
	{ }
};

static struct input_handler key_handler = {
	.name = "miel-key-test",
	.event = key_event,
	.connect = key_connect,
	.disconnect = key_disconnect,
	.id_table = key_ids,
};

static void next_sample(int value)
{
	WRITE_ONCE(sample, value);
	flush_delayed_work(&power_work);
}

static int __init test_init(void)
{
	int ret;

	ret = input_register_handler(&key_handler);
	if (ret)
		return ret;
	ret = -EINVAL;
	if (power_key || power_start() || power_input)
		goto out;
	power_key = true;
	if (power_start())
		goto out;
	next_sample(BIT(1));
	next_sample(0);
	next_sample(0);
	next_sample(BIT(1));
	next_sample(BIT(1));
	if (presses != 1 || releases != 1 || power_pressed)
		goto stop;
	pr_info("MIEL_POWER_SHORT_OK presses=%u releases=%u\n", presses, releases);
	next_sample(0);
	next_sample(-EIO);
	if (presses != 2 || releases != 2 || power_pressed)
		goto stop;
	next_sample(0);
	if (presses != 3 || !power_pressed)
		goto stop;
	ret = 0;
stop:
	power_stop();
	if (!ret && (releases != 3 || power_input || delayed_work_pending(&power_work)))
		ret = -EINVAL;
out:
	input_unregister_handler(&key_handler);
	if (!ret)
		pr_info("MIEL_POWER_TEST_OK error_release=1 stop_release=1\n");
	return ret;
}
module_init(test_init);
MODULE_DESCRIPTION("Miel PMIC power key input self-test");
MODULE_LICENSE("GPL");
