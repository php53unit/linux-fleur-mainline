/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_MCU_RESET_H
#define MIEL_MCU_RESET_H
#include <linux/reset.h>
#include <dt-bindings/reset/mediatek,mt6785-resets.h>
#include "miel-consys.h"

/* Статус берём у владельца TOPRGU. Вторая карта регистров не нужна.
 * У старого mtk_wdt нет .status, поэтому отказ происходит до питания.
 */
static int mcu_observe(struct reset_control *rst, struct cs_status *s)
{
	int ret;

	if (IS_ERR_OR_NULL(rst))
		return -ENODEV;
	ret = reset_control_status(rst);
	if (ret < 0)
		return ret;
	s->swrst = ret ? BIT(MT6785_TOPRGU_CONN_MCU_RST) : 0;
	return 0;
}

#endif
