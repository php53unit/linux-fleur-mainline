// SPDX-License-Identifier: GPL-2.0-only
/* SWTP для одной линии Fleur. Полярность соответствует штатному level IRQ. */
#include <linux/gpio.h>
#include <linux/gpio/consumer.h>
#include <linux/interrupt.h>
#include <linux/irq.h>
#include <linux/jiffies.h>
#include <linux/of.h>
#include <linux/of_gpio.h>
#include <linux/of_irq.h>
#include <linux/workqueue.h>
#include <mt-plat/mtk_ccci_common.h>
#include "ccci_fsm.h"
#include "fleur-platform.h"

#define FLEUR_TX_ALLOWED 0
#define FLEUR_TX_BLOCKED 1

static int swtp_gpio = -1;
static int swtp_irq;
static int swtp_mode = FLEUR_TX_BLOCKED;
static atomic_t swtp_retries = ATOMIC_INIT(0);
static void fleur_swtp_send(struct work_struct *work);
static DECLARE_DELAYED_WORK(swtp_work, fleur_swtp_send);

static void fleur_swtp_send(struct work_struct *work)
{
	int mode = READ_ONCE(swtp_mode);
	int ret;

	/* До HS2 транспорт системных сообщений ещё не готов. */
	if (ccci_fsm_get_md_state(0) != BOOT_WAITING_FOR_HS2 &&
	    ccci_fsm_get_md_state(0) != READY)
		ret = -EAGAIN;
	else
		ret = exec_ccci_kern_func_by_md_id(0, ID_UPDATE_TX_POWER,
						  (char *)&mode, sizeof(mode));
	if (ret && atomic_inc_return(&swtp_retries) <= 3)
		schedule_delayed_work(&swtp_work, 2 * HZ);
}

static void fleur_swtp_notify(void)
{
	atomic_set(&swtp_retries, 0);
	mod_delayed_work(system_wq, &swtp_work, 0);
}

static irqreturn_t fleur_swtp_irq(int irq, void *data)
{
	int level = gpio_get_value_cansleep(swtp_gpio);
	int ret;

	if (level < 0) {
		WRITE_ONCE(swtp_mode, FLEUR_TX_BLOCKED);
		fleur_ccci_rf_mark_ready(false);
		disable_irq_nosync(irq);
		fleur_swtp_notify();
		return IRQ_HANDLED;
	}

	/* В штатном SWTP следующий IRQ ожидает противоположный уровень. */
	ret = irq_set_irq_type(irq, level ? IRQ_TYPE_LEVEL_LOW : IRQ_TYPE_LEVEL_HIGH);
	if (ret) {
		WRITE_ONCE(swtp_mode, FLEUR_TX_BLOCKED);
		fleur_ccci_rf_mark_ready(false);
		disable_irq_nosync(irq);
	} else {
		WRITE_ONCE(swtp_mode, level ? FLEUR_TX_BLOCKED : FLEUR_TX_ALLOWED);
	}
	fleur_swtp_notify();
	return IRQ_HANDLED;
}

static int fleur_swtp_request(int md_id, int data)
{
	if (md_id != 0)
		return -EINVAL;
	fleur_swtp_notify();
	return 0;
}

int fleur_swtp_init(int md_id)
{
	struct device_node *node;
	u32 debounce;
	unsigned int type;
	int gpio, irq, level, ret;

	if (md_id != 0 || !of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	if (swtp_gpio >= 0)
		return -EBUSY;

	node = of_find_node_by_name(NULL, "swtp");
	if (!node)
		return -ENODEV;
	if (!of_device_is_available(node)) {
		of_node_put(node);
		return -ENODEV;
	}
	gpio = of_get_named_gpio(node, "deb-gpios", 0);
	ret = of_property_read_u32(node, "debounce", &debounce);
	irq = irq_of_parse_and_map(node, 0);
	of_node_put(node);
	if (gpio < 0 || ret || !irq)
		return -EINVAL;
	type = irq_get_trigger_type(irq);
	if (type != IRQ_TYPE_LEVEL_LOW && type != IRQ_TYPE_LEVEL_HIGH)
		return -EINVAL;
	ret = gpio_request_one(gpio, GPIOF_IN, "fleur-swtp");
	if (ret)
		return ret;
	ret = gpiod_set_debounce(gpio_to_desc(gpio), debounce);
	if (ret)
		goto free_gpio;
	level = gpio_get_value_cansleep(gpio);
	if (level < 0) {
		ret = level;
		goto free_gpio;
	}
	swtp_gpio = gpio;
	swtp_irq = irq;
	WRITE_ONCE(swtp_mode, level ? FLEUR_TX_BLOCKED : FLEUR_TX_ALLOWED);
	fleur_ccci_rf_mark_ready(true);
	ret = request_threaded_irq(irq, NULL, fleur_swtp_irq,
		IRQF_ONESHOT | (level ? IRQF_TRIGGER_LOW : IRQF_TRIGGER_HIGH),
		"fleur-swtp", &swtp_gpio);
	if (ret)
		goto reset_gpio;
	ret = register_ccci_sys_call_back(md_id, MD_SW_MD1_TX_POWER_REQ,
					 fleur_swtp_request);
	if (ret)
		goto free_irq;
	return 0;

free_irq:
	free_irq(swtp_irq, &swtp_gpio);
	cancel_delayed_work_sync(&swtp_work);
reset_gpio:
	fleur_ccci_rf_mark_ready(false);
	swtp_gpio = -1;
	swtp_irq = 0;
	WRITE_ONCE(swtp_mode, FLEUR_TX_BLOCKED);
free_gpio:
	gpio_free(gpio);
	return ret;
}

int swtp_init(int md_id)
{
	if (!fleur_ccci_platform_ready())
		return -EPROBE_DEFER;
	return fleur_swtp_init(md_id);
}
