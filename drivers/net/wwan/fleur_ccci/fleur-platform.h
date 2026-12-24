/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_CCCI_PLATFORM_H
#define FLEUR_CCCI_PLATFORM_H

#include <linux/types.h>
#include <mach/mtk_pbm.h>

struct device;
struct clk;
struct module;

/*
 * Встроенный поставщик регистрируется до subsys_initcall.
 * claim проверяет плату, владение MD1, EMI и право менять общие линии питания,
 * включая ограничения RF. Саму подготовку PMIC выполняет общий PWRAP.
 * При ошибке он не должен оставлять захваченные ресурсы.
 * release освобождает ресурсы только после подтверждённой остановки MD1.
 * При невозможности остановки поставщик сохраняет владение.
 * ops и функции должны существовать всё время работы ядра.
 */
struct fleur_ccci_platform_ops {
	/* Модуль поставщика закрепляется на всё время работы CCCI. */
	struct module *owner;
	/* Только поставщик платы может разрешить привязку отключённого узла DT. */
	bool allow_disabled_node;
	/* Полученный clk должен освобождаться при удалении устройства. */
	struct clk *(*get_clock)(struct device *dev, const char *name);
	int (*early_validate)(void);
	int (*claim)(struct device *dev);
	void (*release)(struct device *dev);
	/* 1 только при аппаратно подтверждённой остановке MD1. */
	int (*md1_is_off)(struct device *dev);
	void (*clock_flightmode)(bool on);
	void (*budget_init)(enum pbm_kicker kicker);
	void (*budget_kick)(enum pbm_kicker kicker, bool status);
};

int fleur_ccci_platform_register(const struct fleur_ccci_platform_ops *ops);
bool fleur_ccci_platform_ready(void);
bool fleur_ccci_allow_disabled_node(void);
struct clk *fleur_md1_get_gate(struct device *dev, const char *name);
struct clk *fleur_ccci_get_clock(struct device *dev, const char *name);
bool fleur_ccci_rf_ready(void);
void fleur_ccci_rf_mark_ready(bool ready);
int fleur_swtp_init(int md_id);
int fleur_ccci_memory_claim(struct device *dev);
void fleur_ccci_memory_release(struct device *dev);
int fleur_ccci_claim(struct device *dev);
int fleur_ccci_pmic_prepare(struct device *dev);
int fleur_ccci_md1_power_on(struct device *dev);
int fleur_ccci_md1_power_off(struct device *dev);
void fleur_ccci_util_ready(void);
bool fleur_ccci_util_is_ready(void);
#endif
