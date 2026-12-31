// SPDX-License-Identifier: GPL-2.0-only
/* Владение MD1 на miel. До захвата ресурсов и проверки BROM питание не меняется. */
#include <linux/clk-provider.h>
#include <linux/device.h>
#include <linux/err.h>
#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/of_platform.h>
#include <linux/platform_device.h>
#include <linux/slab.h>
#include "fleur-platform.h"
#include "fleur-md1-clk.h"
#include "fleur-md1-domain.h"
#include "fleur-md1-pmic.h"

static DEFINE_MUTEX(board_lock);
static struct {
	struct device *owner;
	struct fleur_md1_domain domain;
	struct resource ccif[2];
	bool reserved[2];
	bool rail_owned;
	bool brom_verified;
	bool fault;
	bool flight;
	int rail_error;
	bool budget;
} board;

static int board_resources(struct resource *resources)
{
	struct device_node *node;
	int i, ret = 0;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	node = of_find_compatible_node(NULL, NULL, "mediatek,mddriver");
	if (!node)
		return -ENODEV;
	if (of_device_is_available(node)) {
		ret = -EBUSY;
		goto out;
	}
	for (i = 0; i < 2; i++) {
		ret = of_address_to_resource(node, i, &resources[i]);
		if (ret || resources[i].start != 0x10209000 + i * 0x1000 ||
		    resource_size(&resources[i]) != 0x1000) {
			ret = -EINVAL;
			break;
		}
	}
out:
	of_node_put(node);
	return ret;
}

static int board_validate(void)
{
	struct resource resources[2];

	return board_resources(resources);
}

static int board_brom_pass(void)
{
	struct device_node *node;
	struct resource res;
	void __iomem *base;
	int ret, i;

	node = of_find_compatible_node(NULL, NULL, "mediatek,security_ao");
	if (!node)
		return -ENODEV;
	ret = of_address_to_resource(node, 0, &res);
	if (ret || res.start != 0x1001a000 || resource_size(&res) < 0x834) {
		of_node_put(node);
		return -EINVAL;
	}
	base = of_iomap(node, 0);
	of_node_put(node);
	if (!base)
		return -ENOMEM;
	for (i = 0; i < 4; i++)
		if (readl(base + 0x824 + i * 4) != 1)
			break;
	iounmap(base);
	return i == 4 ? 0 : -EACCES;
}

/* Вызывать только под board_lock и после подтверждённой остановки MD1. */
static void board_drop(struct device *dev)
{
	int i;

	for (i = 1; i >= 0; i--)
		if (board.reserved[i]) {
			release_mem_region(board.ccif[i].start,
					   resource_size(&board.ccif[i]));
			board.reserved[i] = false;
		}
	if (board.owner) {
		put_device(board.owner);
		board.owner = NULL;
	}
}

static int board_claim(struct device *dev)
{
	struct platform_device *existing;
	struct device_node *node;
	int ret, i;

	mutex_lock(&board_lock);
	if (board.owner || board.fault) {
		ret = -EBUSY;
		goto out;
	}
	ret = board_resources(board.ccif);
	if (ret)
		goto out;
	node = of_find_compatible_node(NULL, NULL, "mediatek,mddriver");
	existing = of_find_device_by_node(node);
	of_node_put(node);
	if (!existing || &existing->dev != dev) {
		if (existing)
			put_device(&existing->dev);
		ret = -EBUSY;
		goto out;
	}
	put_device(&existing->dev);
	for (i = 0; i < 2; i++) {
		if (!request_mem_region(board.ccif[i].start,
					resource_size(&board.ccif[i]), "fleur-md1")) {
			ret = -EBUSY;
			goto drop;
		}
		board.reserved[i] = true;
	}
	ret = fleur_md1_domain_init(&board.domain);
	if (ret)
		goto drop;
	ret = fleur_md1_domain_state(&board.domain);
	if (ret < 0)
		goto drop;
	/* Окно BROM доступно только при открытой шине MD1. */
	if (ret == 1) {
		ret = board_brom_pass();
		if (ret)
			goto drop;
		board.brom_verified = true;
	} else if (!board.brom_verified) {
		ret = -EAGAIN;
		goto drop;
	}
	ret = fleur_md1_pmic_acquire(dev);
	if (ret)
		goto drop;
	board.rail_owned = true;
	board.owner = get_device(dev);
	board.rail_error = 0;
	/* Штатный BROM уже завершился. Останавливаем MD1 до очистки общей памяти. */
	if (fleur_md1_domain_state(&board.domain) == 1) {
		ret = fleur_md1_domain_off(&board.domain);
		if (ret) {
			board.fault = true;
			dev_err(dev, "MD1 не остановлен, ресурсы удерживаются: %d\n", ret);
			goto out;
		}
	}
	ret = fleur_md1_domain_state(&board.domain);
	if (ret != 0) {
		board.fault = true;
		ret = ret < 0 ? ret : -EUCLEAN;
		goto out;
	}
	ret = 0;
	goto out;
drop:
	board_drop(dev);
out:
	mutex_unlock(&board_lock);
	return ret;
}

static void board_release(struct device *dev)
{
	int ret;

	mutex_lock(&board_lock);
	if (board.owner != dev)
		goto out;
	/* При неизвестном состоянии нельзя отдавать память и менять общие линии. */
	ret = fleur_md1_domain_state(&board.domain);
	if (board.fault || ret != 0) {
		board.fault = true;
		dev_err(dev, "MD1: ресурсы удерживаются, состояние %d\n", ret);
		goto out;
	}
	if (board.rail_owned) {
		ret = fleur_md1_pmic_release();
		if (ret) {
			board.fault = true;
			dev_err(dev, "MD1: ошибка восстановления питания %d\n", ret);
			goto out;
		}
		board.rail_owned = false;
	}
	board_drop(dev);
out:
	mutex_unlock(&board_lock);
}

struct board_clock {
	struct clk_hw hw;
	struct device *dev;
	bool powered;
};

static int board_prepare_rails(void)
{
	int ret;

	if (!board.owner || board.fault)
		return -EPERM;
	if (fleur_md1_pmic_restore_pending()) {
		/* Перед повторной сверкой заново подтверждаем изоляцию MD1. */
		ret = fleur_md1_domain_state(&board.domain);
		if (ret) {
			board.fault = true;
			return ret < 0 ? ret : -EUCLEAN;
		}
		ret = fleur_md1_pmic_unprepare();
		if (ret) {
			if (!fleur_md1_pmic_restore_pending())
				board.fault = true;
			return ret;
		}
	}
	return fleur_md1_pmic_prepare();
}

static int board_clock_prepare(struct clk_hw *hw)
{
	struct board_clock *clock = container_of(hw, struct board_clock, hw);
	int ret;

	mutex_lock(&board_lock);
	if (board.owner != clock->dev || board.fault)
		ret = -EPERM;
	else if (board.rail_error)
		ret = board.rail_error;
	else {
		/* Callback PMIC не возвращает ошибку, поэтому проверяем её здесь. */
		ret = board_prepare_rails();
		if (ret)
			dev_err(clock->dev, "MD1: PMIC prepare failed: %d\n", ret);
		else {
			ret = fleur_md1_domain_on(&board.domain);
			if (ret)
				dev_err(clock->dev, "MD1: domain on failed: %d\n", ret);
		}
		if (!ret)
			WRITE_ONCE(clock->powered, true);
		else if (board.domain.faulted)
			board.fault = true;
	}
	mutex_unlock(&board_lock);
	return ret;
}

static void board_clock_unprepare(struct clk_hw *hw)
{
	struct board_clock *clock = container_of(hw, struct board_clock, hw);
	int ret;

	mutex_lock(&board_lock);
	if (board.owner != clock->dev || board.fault)
		goto out;
	fleur_md1_pmic_before_off();
	ret = fleur_md1_domain_off(&board.domain);
	if (ret) {
		board.fault = true;
		dev_err(clock->dev, "MD1: ошибка отключения %d\n", ret);
	} else {
		WRITE_ONCE(clock->powered, false);
		/* Общие линии возвращаем только после аппаратной остановки MD1. */
		ret = fleur_md1_pmic_unprepare();
		if (ret && !fleur_md1_pmic_restore_pending()) {
			board.fault = true;
			dev_err(clock->dev, "MD1: восстановление питания: %d\n", ret);
		}
	}
out:
	mutex_unlock(&board_lock);
}

static int board_clock_is_enabled(struct clk_hw *hw)
{
	struct board_clock *clock = container_of(hw, struct board_clock, hw);

	return READ_ONCE(clock->powered);
}

static const struct clk_ops board_clock_ops = {
	.is_enabled = board_clock_is_enabled,
	.prepare = board_clock_prepare,
	.unprepare = board_clock_unprepare,
};

static struct clk *board_get_clock(struct device *dev, const char *name)
{
	struct board_clock *clock;
	struct clk_init_data init = {};
	int ret;

	if (strcmp(name, "scp-sys-md1-main"))
		return fleur_md1_get_gate(dev, name);
	clock = devm_kzalloc(dev, sizeof(*clock), GFP_KERNEL);
	if (!clock)
		return ERR_PTR(-ENOMEM);
	clock->dev = dev;
	init.name = "fleur-md1-main";
	init.ops = &board_clock_ops;
	clock->hw.init = &init;
	ret = devm_clk_hw_register(dev, &clock->hw);
	if (ret)
		return ERR_PTR(ret);
	return devm_clk_hw_get_clk(dev, &clock->hw, name);
}

static void board_pmic_on(void)
{
	mutex_lock(&board_lock);
	board.rail_error = board_prepare_rails();
	mutex_unlock(&board_lock);
}

/* В штатной реализации miel аппаратный clkbuf callback слабый и пустой. */
static void board_flightmode(bool on)
{
	mutex_lock(&board_lock);
	board.flight = on;
	mutex_unlock(&board_lock);
}

/* Для этой платы DISABLE_DLPT_FEATURE отключает PBM у производителя. */
static void board_budget_init(enum pbm_kicker kicker)
{
}

static void board_budget_kick(enum pbm_kicker kicker, bool on)
{
	mutex_lock(&board_lock);
	if (kicker == KR_MD1)
		board.budget = on;
	mutex_unlock(&board_lock);
}

static const struct fleur_ccci_platform_ops board_ops = {
	.owner = THIS_MODULE,
	.allow_disabled_node = true,
	.get_clock = board_get_clock,
	.early_validate = board_validate,
	.claim = board_claim,
	.release = board_release,
	.pmic_setting_on = board_pmic_on,
	.clock_flightmode = board_flightmode,
	.budget_init = board_budget_init,
	.budget_kick = board_budget_kick,
};

static int __init board_init(void)
{
	int ret = board_validate();

	if (ret)
		return ret;
	/* Регистрация поставщика сама по себе не включает MD1. */
	return fleur_ccci_platform_register(&board_ops);
}
module_init(board_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Поставщик MD1 для Xiaomi miel");
