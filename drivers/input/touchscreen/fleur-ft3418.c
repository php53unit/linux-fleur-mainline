// SPDX-License-Identifier: GPL-2.0-only
/*
 * Минимальная поддержка FT3418 для проверки сенсора Fleur.
 * Прошивка контроллера не изменяется.
 */
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/workqueue.h>
#include <linux/property.h>

#define FLEUR_POINTS 10
#define FLEUR_FRAME_SIZE (3 + 6 * FLEUR_POINTS)

struct fleur_touch {
	struct i2c_client *client;
	struct input_dev *input;
	struct delayed_work poll;
	struct mutex lock;
	bool irq_seen;
	bool active;
};

static void fleur_touch_report(struct fleur_touch *ts)
{
	u8 reg = 0, buf[FLEUR_FRAME_SIZE];
	struct i2c_msg msgs[] = {
		{ .addr = ts->client->addr, .len = 1, .buf = &reg },
		{ .addr = ts->client->addr, .flags = I2C_M_RD,
		  .len = sizeof(buf), .buf = buf },
	};
	int i, count;

	if (i2c_transfer(ts->client->adapter, msgs, ARRAY_SIZE(msgs)) != 2)
		return;

	count = buf[2] & 0x0f;
	if (count > FLEUR_POINTS)
		return;

	/* Отсутствующие в кадре контакты освобождаются при синхронизации. */
	for (i = 0; count && i < FLEUR_POINTS; i++) {
		u8 *p = &buf[3 + 6 * i];
		int id = p[2] >> 4;
		int event = p[0] >> 6;
		int x = ((p[0] & 0x0f) << 8) | p[1];
		int y = ((p[2] & 0x0f) << 8) | p[3];

		if (id >= FLEUR_POINTS)
			break;
		if (event != 0 && event != 2)
			continue;
		if (x >= 1080 || y >= 2400)
			continue;
		input_mt_slot(ts->input, id);
		input_mt_report_slot_state(ts->input, MT_TOOL_FINGER, true);
		input_report_abs(ts->input, ABS_MT_POSITION_X, x);
		input_report_abs(ts->input, ABS_MT_POSITION_Y, y);
	}
	ts->active = count > 0;
	input_mt_sync_frame(ts->input);
	input_sync(ts->input);
}

static irqreturn_t fleur_touch_irq(int irq, void *data)
{
	struct fleur_touch *ts = data;

	WRITE_ONCE(ts->irq_seen, true);
	mutex_lock(&ts->lock);
	fleur_touch_report(ts);
	mutex_unlock(&ts->lock);
	return IRQ_HANDLED;
}

static void fleur_touch_poll(struct work_struct *work)
{
	struct fleur_touch *ts = container_of(to_delayed_work(work),
					      struct fleur_touch, poll);
	int count;

	/* Пока EINT не подтверждён, читаем короткий статус контактов. */
	mutex_lock(&ts->lock);
	if (!READ_ONCE(ts->irq_seen)) {
		count = i2c_smbus_read_byte_data(ts->client, 2);
		if (count >= 0 && ((count & 0x0f) || ts->active))
			fleur_touch_report(ts);
	}
	mutex_unlock(&ts->lock);
	if (!READ_ONCE(ts->irq_seen))
		schedule_delayed_work(&ts->poll, msecs_to_jiffies(20));
}

static void fleur_touch_cancel_poll(void *data)
{
	struct fleur_touch *ts = data;

	cancel_delayed_work_sync(&ts->poll);
}

static void fleur_touch_power_off(void *data)
{
	struct gpio_desc **gpios = data;

	gpiod_set_value_cansleep(gpios[0], 1);
	gpiod_set_value_cansleep(gpios[1], 0);
}

static int fleur_touch_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct fleur_touch *ts;
	struct gpio_desc **gpios;
	int id, ret, i;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C))
		return -EOPNOTSUPP;
	if (client->irq <= 0)
		return -EINVAL;
	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	gpios = devm_kcalloc(dev, 2, sizeof(*gpios), GFP_KERNEL);
	if (!ts || !gpios)
		return -ENOMEM;
	gpios[0] = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(gpios[0]))
		return dev_err_probe(dev, PTR_ERR(gpios[0]), "reset GPIO\n");
	gpios[1] = devm_gpiod_get(dev, "avdd", GPIOD_OUT_HIGH);
	if (IS_ERR(gpios[1]))
		return dev_err_probe(dev, PTR_ERR(gpios[1]), "avdd GPIO\n");
	ret = devm_add_action_or_reset(dev, fleur_touch_power_off, gpios);
	if (ret)
		return ret;
	msleep(20);
	gpiod_set_value_cansleep(gpios[0], 0);
	msleep(200);
	for (i = 0; i < 10; i++) {
		id = i2c_smbus_read_byte_data(client, 0xa3);
		if (id == 0x54)
			break;
		msleep(50);
	}
	if (id != 0x54)
		return dev_err_probe(dev, -ENODEV, "unexpected chip ID %d\n", id);
	mutex_init(&ts->lock);
	INIT_DELAYED_WORK(&ts->poll, fleur_touch_poll);
	ts->client = client;
	ts->input = devm_input_allocate_device(dev);
	if (!ts->input)
		return -ENOMEM;
	ts->input->name = "FocalTech FT3418 Touchscreen";
	ts->input->id.bustype = BUS_I2C;
	input_set_abs_params(ts->input, ABS_MT_POSITION_X, 0, 1079, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_POSITION_Y, 0, 2399, 0, 0);
	ret = input_mt_init_slots(ts->input, FLEUR_POINTS,
				  INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
	if (ret)
		return ret;
	ret = input_register_device(ts->input);
	if (ret)
		return ret;
	ret = devm_request_threaded_irq(dev, client->irq, NULL, fleur_touch_irq,
					IRQF_ONESHOT, dev_name(dev), ts);
	if (ret)
		return dev_err_probe(dev, ret, "request IRQ\n");
	ret = devm_add_action_or_reset(dev, fleur_touch_cancel_poll, ts);
	if (ret)
		return ret;
	schedule_delayed_work(&ts->poll, msecs_to_jiffies(20));
	return 0;
}

static const struct of_device_id fleur_touch_of_match[] = {
	{ .compatible = "focaltech,ft3418-fleur" },
	{ }
};
MODULE_DEVICE_TABLE(of, fleur_touch_of_match);

static struct i2c_driver fleur_touch_driver = {
	.driver = {
		.name = "fleur-ft3418",
		.of_match_table = fleur_touch_of_match,
	},
	.probe = fleur_touch_probe,
};
module_i2c_driver(fleur_touch_driver);
MODULE_LICENSE("GPL");
