// SPDX-License-Identifier: GPL-2.0
/* Боковые кнопки Miel. Общий опрос без перенастройки IRQ и выводов. */
#include <linux/gpio/consumer.h>
#include <linux/gpio/driver.h>
#include <linux/input.h>
#include <linux/of.h>
#include <linux/kthread.h>
#include <linux/workqueue.h>

static bool power_key;
module_param(power_key, bool, 0444);
MODULE_PARM_DESC(power_key, "Enable Miel power and volume keys");

static struct input_dev *power_input;
static struct delayed_work power_work;
static struct kthread_worker *power_io;
static bool power_pressed, up_pressed, down_pressed;
static bool have_up, have_down;

#ifndef MIEL_KEY_TEST
static struct gpio_device *key_gpio;
static struct gpio_desc *down_gpio;

static void volume_setup(void)
{
	struct device_node *kp __free(device_node) = of_find_node_by_path("/kp@10010000");
	struct device_node *ctrl __free(device_node) = of_find_node_by_path("/pinctrl");
	struct device_node *group __free(device_node) = NULL;
	struct device_node *pins __free(device_node) = NULL;
	u32 v;

	if (!of_machine_is_compatible("xiaomi,miel") || !kp ||
	    !of_device_is_available(kp))
		return;

	/* У Xiaomi HOMEKEY контроллера MT6366 выведен на «+». */
	have_up = !of_property_read_u32(kp, "mediatek,kpd-sw-rstkey", &v) &&
		  v == KEY_VOLUMEUP &&
		  !of_property_read_u32(kp, "mediatek,kpd-hw-rstkey", &v) && v == 17;
	if (!ctrl || of_property_read_u32_index(kp, "mediatek,kpd-hw-init-map", 0, &v) ||
	    v != KEY_VOLUMEDOWN)
		return;
	group = of_parse_phandle(kp, "pinctrl-0", 0);
	if (!group || group->parent != ctrl)
		return;
	pins = of_get_child_by_name(group, "pins_cmd_dat");
	if (!pins || of_property_read_u32(pins, "pinmux", &v) || v != 0x5001)
		return;

	/* LK оставляет GPIO80 в KPCOL0. Запрос линии сменил бы её функцию.
	 * Держим ссылку на контроллер и читаем только физический уровень DIN.
	 */
	key_gpio = gpio_device_find_by_fwnode(of_fwnode_handle(ctrl));
	if (!key_gpio)
		return;
	down_gpio = gpio_device_get_desc(key_gpio, 80);
	have_down = !IS_ERR_OR_NULL(down_gpio) &&
		    gpiod_get_direction(down_gpio) == GPIO_LINE_DIRECTION_IN;
}

static int volume_down_read(void)
{
	return gpiod_get_raw_value_cansleep(down_gpio);
}

static void volume_close(void)
{
	if (key_gpio)
		gpio_device_put(key_gpio);
	key_gpio = NULL;
	down_gpio = NULL;
}
#endif

static int power_read(u16 *status)
{
	guard(mutex)(&wacs_lock);
	return pmic_read(MT6358_TOPSTATUS, status);
}

struct power_query {
	struct kthread_work work;
	u16 status;
	int rc;
};

static void power_query_run(struct kthread_work *work)
{
	struct power_query *q = container_of(work, struct power_query, work);

	q->rc = power_read(&q->status);
}

/* На загруженном CPU обычный kworker иногда просыпался через 6–8 мс,
 * удерживая WACS2. Только чтение PMIC выполняем в потоке FIFO 1.
 * Вызов синхронный: при заморозке или остановке power_work на шине
 * не останется запроса. Поток ввода-вывода не замораживаем отдельно. */
static int power_poll_read(u16 *status)
{
	struct power_query q = {};

	kthread_init_work(&q.work, power_query_run);
	if (!kthread_queue_work(power_io, &q.work))
		return -EBUSY;
	kthread_flush_work(&q.work);
	if (!q.rc)
		*status = q.status;
	return q.rc;
}

static void key_change(unsigned int code, bool *old, bool pressed)
{
	if (*old == pressed)
		return;
	*old = pressed;
	input_report_key(power_input, code, pressed);
}

static void power_poll(struct work_struct *work)
{
	u16 status;
	int ret = power_poll_read(&status);
	int down = have_down ? volume_down_read() : 1;

	/* Ошибка одного источника отпускает только его клавиши. */
	if (ret)
		pr_warn_ratelimited("miel-pwrap: key status failed: %d\n", ret);
	if (down < 0)
		pr_warn_ratelimited("miel-pwrap: GPIO80 failed: %d\n", down);
	key_change(KEY_POWER, &power_pressed, !ret && !(status & BIT(1)));
	key_change(KEY_VOLUMEUP, &up_pressed, have_up && !ret && !(status & BIT(3)));
	key_change(KEY_VOLUMEDOWN, &down_pressed, down == 0);
	input_sync(power_input);
	queue_delayed_work(system_freezable_wq, &power_work,
			   msecs_to_jiffies(ret ? 1000 : 40));
}

static int power_start(void)
{
	struct input_dev *input;
	u16 status;
	int ret;

	if (!power_key)
		return 0;
	ret = power_read(&status);
	if (ret)
		return ret;
	input = input_allocate_device();
	if (!input)
		return -ENOMEM;
	volume_setup();
	/* Не выдаём нажатие, если клавиша удерживалась при загрузке. */
	power_pressed = !(status & BIT(1));
	up_pressed = have_up && !(status & BIT(3));
	down_pressed = have_down && volume_down_read() == 0;
	input->name = "Miel PMIC power key";
	input->phys = "miel-pwrap/input0";
	input->id.bustype = BUS_HOST;
	input_set_capability(input, EV_KEY, KEY_POWER);
	if (have_up)
		input_set_capability(input, EV_KEY, KEY_VOLUMEUP);
	if (have_down)
		input_set_capability(input, EV_KEY, KEY_VOLUMEDOWN);
	power_io = kthread_create_worker(0, "miel-key-io");
	if (IS_ERR(power_io)) {
		ret = PTR_ERR(power_io);
		power_io = NULL;
		goto free_input;
	}
	sched_set_fifo_low(power_io->task);
	wake_up_process(power_io->task);
	ret = input_register_device(input);
	if (ret) {
		kthread_destroy_worker(power_io);
		power_io = NULL;
		goto free_input;
	}
	power_input = input;
	INIT_DELAYED_WORK(&power_work, power_poll);
	queue_delayed_work(system_freezable_wq, &power_work, msecs_to_jiffies(40));
	pr_info("miel-pwrap: power key polling enabled volume_up=%d volume_down=%d\n",
		have_up, have_down);
	return 0;

free_input:
	input_free_device(input);
	volume_close();
	have_up = have_down = false;
	return ret;
}

static void power_stop(void)
{
	if (!power_input)
		return;
	cancel_delayed_work_sync(&power_work);
	kthread_destroy_worker(power_io);
	power_io = NULL;
	key_change(KEY_POWER, &power_pressed, false);
	key_change(KEY_VOLUMEUP, &up_pressed, false);
	key_change(KEY_VOLUMEDOWN, &down_pressed, false);
	input_sync(power_input);
	input_unregister_device(power_input);
	power_input = NULL;
	volume_close();
	have_up = have_down = false;
}
