// SPDX-License-Identifier: GPL-2.0-only
/* PWRAP общий с Wi-Fi и SD. Все вызовы сериализованы md1_lock. */
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/gpio.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/miel-gpio.h>
#include <linux/miel-pwrap-md1.h>
#include "fleur-md1-pmic.h"

static struct {
	struct device *owner;
	int gpio;
	bool core, prepared, pending, fault;
	struct miel_md1_rail411 snapshot, before_off;
	int before_off_error;
	typeof(&miel_pwrap_md1_rail411_snapshot) snapshot_fn;
	typeof(&miel_pwrap_md1_rail411_prepare) prepare_fn;
	typeof(&miel_pwrap_md1_rail411_restore) restore_fn;
} rail;

static void fleur_md1_pmic_put_symbols(void)
{
	if (rail.restore_fn)
		symbol_put(miel_pwrap_md1_rail411_restore);
	if (rail.prepare_fn)
		symbol_put(miel_pwrap_md1_rail411_prepare);
	if (rail.snapshot_fn)
		symbol_put(miel_pwrap_md1_rail411_snapshot);
	rail.restore_fn = NULL;
	rail.prepare_fn = NULL;
	rail.snapshot_fn = NULL;
}

int fleur_md1_pmic_acquire(struct device *dev)
{
	struct device_node *node;
	struct gpio_desc *desc;
	int gpio, first, second, ret;

	if (rail.owner)
		return -EBUSY;
	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	rail.snapshot_fn = symbol_get(miel_pwrap_md1_rail411_snapshot);
	rail.prepare_fn = symbol_get(miel_pwrap_md1_rail411_prepare);
	rail.restore_fn = symbol_get(miel_pwrap_md1_rail411_restore);
	if (!rail.snapshot_fn || !rail.prepare_fn || !rail.restore_fn) {
		ret = -EPROBE_DEFER;
		goto put_symbols;
	}
	/* Штатный MT6781 выбирает сетку по входу pmic,init_gpio. */
	node = of_find_compatible_node(NULL, NULL, "mediatek,mt-pmic");
	if (!node) {
		ret = -ENODEV;
		goto put_symbols;
	}
	gpio = miel_gpio_number(node, "pmic,init_gpio", 0);
	of_node_put(node);
	if (gpio < 0) {
		ret = gpio;
		goto put_symbols;
	}
	ret = gpio_request(gpio, "fleur-md1-grid");
	if (ret)
		goto put_symbols;
	desc = gpio_to_desc(gpio);
	if (!desc || gpiod_get_direction(desc) != 1) {
		ret = -EINVAL;
		goto free_gpio;
	}
	first = gpiod_get_raw_value_cansleep(desc);
	usleep_range(10, 30);
	second = gpiod_get_raw_value_cansleep(desc);
	if (first < 0 || second < 0 || first != second) {
		ret = -EAGAIN;
		goto free_gpio;
	}
	ret = rail.snapshot_fn(&rail.snapshot);
	if (ret)
		goto free_gpio;
	if (!rail.snapshot.vmodem_set ||
	    rail.snapshot.vmodem_set != rail.snapshot.vmodem_actual) {
		ret = -EUCLEAN;
		goto free_gpio;
	}
	rail.owner = dev;
	rail.gpio = gpio;
	rail.core = !!first;
	rail.prepared = false;
	rail.pending = false;
	rail.fault = false;
	return 0;

free_gpio:
	gpio_free(gpio);
put_symbols:
	fleur_md1_pmic_put_symbols();
	return ret;
}

int fleur_md1_pmic_prepare(void)
{
	struct miel_md1_rail411 now;
	int ret;

	if (!rail.owner || rail.fault)
		return -EPERM;
	if (rail.pending)
		return -EAGAIN;
	if (rail.prepared) {
		/* Повторный запуск допускается только при неизменных линиях. */
		ret = rail.snapshot_fn(&now);
		if (ret || now.vmodem_set != rail.snapshot.vmodem_set ||
		    now.vmodem_actual != rail.snapshot.vmodem_set ||
		    (rail.core ? now.vsram_core : now.vsram_others) != 0x4f) {
			/* При ошибке чтения снимок не содержит достоверных значений. */
			if (ret)
				pr_err("fleur-md1: PMIC snapshot failed: %d\n", ret);
			else
				pr_err("fleur-md1: PMIC mismatch vmodem=%x/%x expected=%x vsram=%x core=%d\n",
				       now.vmodem_set, now.vmodem_actual,
				       rail.snapshot.vmodem_set,
				       rail.core ? now.vsram_core : now.vsram_others,
				       rail.core);
			rail.fault = true;
			return ret ? ret : -EUCLEAN;
		}
		return 0;
	}
	ret = rail.prepare_fn(rail.core, rail.snapshot.vmodem_set,
			      rail.snapshot.vmodem_set, rail.core ?
			      rail.snapshot.vsram_core : rail.snapshot.vsram_others);
	if (ret) {
		/* После ошибки записи состояние общей линии может быть неизвестно. */
		rail.fault = true;
		return ret;
	}
	pr_info("fleur-md1: prepared core=%d before vm=%x sram=%x target=%x/4f\n",
		rail.core, rail.snapshot.vmodem_set,
		rail.core ? rail.snapshot.vsram_core : rail.snapshot.vsram_others,
		rail.snapshot.vmodem_set);
	/* Пока нет замера до STOP, понижение подтвердить нельзя. */
	rail.before_off = rail.snapshot;
	rail.before_off_error = 0;
	rail.prepared = true;
	return 0;
}

/* Ошибка замера не должна препятствовать изоляции и остановке MD1. */
void fleur_md1_pmic_before_off(void)
{
	struct miel_md1_rail411 *live = &rail.before_off;

	if (!rail.prepared || rail.fault || rail.pending || !rail.core ||
	    rail.snapshot.vsram_core != 0x4f)
		return;
	rail.before_off_error = rail.snapshot_fn(live);
	if (!rail.before_off_error)
		pr_info("fleur-md1: before off vm=%x/%x core=%x others=%x\n",
			live->vmodem_set, live->vmodem_actual,
			live->vsram_core, live->vsram_others);
}

bool fleur_md1_pmic_restore_pending(void)
{
	return rail.pending && !rail.fault;
}

/* Вызывать только после подтверждённого отключения домена MD1. */
int fleur_md1_pmic_unprepare(void)
{
	struct miel_md1_rail411 now;
	int ret;

	if (!rail.owner || rail.fault)
		return -EPERM;
	if (!rail.prepared)
		return 0;
	/*
	 * При исходном CORE=4f и неизменном задании VMODEM prepare не
	 * записывал ни один селектор. После MD DVFS оба могут быть ниже.
	 * Не принимаем их за новый профиль и не отдаём сеанс PWRAP.
	 */
	rail.pending = false;
	if (rail.core && rail.snapshot.vsram_core == 0x4f) {
		ret = rail.snapshot_fn(&now);
		if (ret)
			goto fault;
		pr_info("fleur-md1: domain off vm=%x/%x core=%x others=%x\n",
			now.vmodem_set, now.vmodem_actual,
			now.vsram_core, now.vsram_others);
		if (rail.before_off_error) {
			ret = rail.before_off_error;
			goto fault;
		}
		if (!now.vmodem_set || now.vmodem_set != now.vmodem_actual ||
		    now.vsram_others != rail.snapshot.vsram_others) {
			ret = -EUCLEAN;
			goto fault;
		}
		/* Не откладываем конфликт, возникший уже после остановки. */
		if (now.vmodem_set < rail.snapshot.vmodem_set &&
		    now.vsram_core && now.vsram_core < 0x4f &&
		    now.vmodem_set == rail.before_off.vmodem_set &&
		    now.vmodem_actual == rail.before_off.vmodem_actual &&
		    now.vsram_core == rail.before_off.vsram_core &&
		    now.vsram_others == rail.before_off.vsram_others) {
			rail.pending = true;
			pr_warn("fleur-md1: PMIC restore pending vm=%x sram=%x expected=%x/4f\n",
				now.vmodem_set, now.vsram_core, rail.snapshot.vmodem_set);
			return -EAGAIN;
		}
	}
	/* PWRAP под своей блокировкой проверяет оба полных слова. */
	ret = rail.restore_fn();
	if (ret)
		goto fault;
	ret = rail.snapshot_fn(&now);
	if (ret)
		goto fault;
	if (now.vmodem_set != rail.snapshot.vmodem_set ||
	    now.vmodem_actual != rail.snapshot.vmodem_actual ||
	    (rail.core ? now.vsram_core : now.vsram_others) !=
	    (rail.core ? rail.snapshot.vsram_core : rail.snapshot.vsram_others)) {
		ret = -EUCLEAN;
		goto fault;
	}
	rail.prepared = false;
	return 0;

fault:
	/* Не повторяем запись после неизвестного результата восстановления. */
	rail.fault = true;
	pr_err("fleur-md1: PMIC restore failed: %d\n", ret);
	return ret;
}

int fleur_md1_pmic_release(void)
{
	int ret;

	if (!rail.owner)
		return 0;
	if (rail.fault)
		return -EUCLEAN;
	ret = fleur_md1_pmic_unprepare();
	if (ret)
		return ret;
	gpio_free(rail.gpio);
	rail.owner = NULL;
	rail.prepared = false;
	fleur_md1_pmic_put_symbols();
	return 0;
}
