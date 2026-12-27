// SPDX-License-Identifier: GPL-2.0
/* Проверяем реальный обработчик на управляемом состоянии входа PMIC. */
#include <linux/module.h>
#include <linux/mfd/mt6358/registers.h>
#include <linux/mutex.h>
#include <linux/input.h>

static DEFINE_MUTEX(wacs_lock);
static int sample = BIT(1) | BIT(3);

#ifdef MIEL_KEY_TEST
static int gpio_level = 1;
static bool mapped;
static unsigned int up_events[2], down_events[2];
static void volume_setup(void);
static void volume_close(void);
static int volume_down_read(void);
#endif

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
#ifdef MIEL_KEY_TEST
	if (type == EV_KEY && (value == 0 || value == 1)) {
		if (code == KEY_VOLUMEUP)
			up_events[value]++;
		if (code == KEY_VOLUMEDOWN)
			down_events[value]++;
	}
#endif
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
	/* После отключения прежнего устройства счётчик open уже недействителен. */
	key_handle = (struct input_handle){};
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

#ifdef MIEL_KEY_TEST
static void volume_setup(void)
{
	have_up = mapped;
	have_down = mapped;
}

static int volume_down_read(void)
{
	lockdep_assert_not_held(&wacs_lock);
	return READ_ONCE(gpio_level);
}

static void volume_close(void)
{
}

static int test_volume(void)
{
	const int idle = BIT(1) | BIT(3);
	int ret = -EINVAL;

	/* Без правильной карты остаётся только Power. */
	WRITE_ONCE(sample, idle);
	if (power_start())
		return -EINVAL;
	if (test_bit(KEY_VOLUMEDOWN, power_input->keybit) ||
	    test_bit(KEY_VOLUMEUP, power_input->keybit))
		goto stop;
	power_stop();
	mapped = true;
	WRITE_ONCE(sample, BIT(1));
	WRITE_ONCE(gpio_level, 0);
	if (power_start())
		return -EINVAL;
	next_sample(BIT(1));
	WRITE_ONCE(gpio_level, 1);
	next_sample(idle);
	if (up_events[1] || down_events[1] || up_events[0] || down_events[0])
		goto stop;
	/* Каждая отдельно, затем обе вместе и ошибки разных шин. */
	next_sample(BIT(1));
	next_sample(BIT(1));
	next_sample(idle);
	if (up_events[1] != 1 || up_events[0] != 1 || down_events[1] || down_events[0])
		goto stop;
	WRITE_ONCE(gpio_level, 0);
	next_sample(idle);
	next_sample(idle);
	WRITE_ONCE(gpio_level, 1);
	next_sample(idle);
	if (down_events[1] != 1 || down_events[0] != 1 || up_events[1] != 1 || up_events[0] != 1)
		goto stop;
	WRITE_ONCE(gpio_level, 0);
	next_sample(BIT(1));
	next_sample(-EIO);
	if (up_events[0] != 2 || down_events[0] != 1 || !down_pressed || up_pressed)
		goto stop;
	WRITE_ONCE(gpio_level, -EIO);
	next_sample(BIT(1));
	if (down_events[0] != 2 || up_events[0] != 2 || down_pressed || !up_pressed)
		goto stop;
	WRITE_ONCE(gpio_level, 0);
	next_sample(0);
	ret = 0;
stop:
	power_stop();
	if (ret || down_events[0] != 3 || down_events[1] != 3 ||
	    up_events[0] != 3 || up_events[1] != 3 ||
	    presses != 4 || releases != 4 || delayed_work_pending(&power_work))
		return -EINVAL;
	pr_info("MIEL_VOLUME_TEST_OK up=3 down=3 held=1 errors=2 stop=1\n");
	return 0;
}
#endif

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
#ifdef MIEL_KEY_TEST
	if (!ret)
		ret = test_volume();
#endif
out:
	input_unregister_handler(&key_handler);
	if (!ret)
		pr_info("MIEL_POWER_TEST_OK error_release=1 stop_release=1\n");
	return ret;
}
module_init(test_init);
MODULE_DESCRIPTION("Miel PMIC power key input self-test");
MODULE_LICENSE("GPL");
