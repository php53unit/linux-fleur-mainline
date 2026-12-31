/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_V31_VCN18_H
#define MIEL_V31_VCN18_H
#include <linux/regmap.h>
#include <linux/regulator/driver.h>
#include <linux/mfd/mt6358/registers.h>

/* Владелец удерживает WACS2 на всём интервале и проверяет право
 * непосредственно в обработчике каждой транзакции. Кэш отключён. */
static int vcn18_request(struct regulator_dev *rdev, bool on)
{
	unsigned int before, after, status;
	int ret;

	if (rdev->desc->enable_reg != MT6358_LDO_VCN18_CON0 ||
	    rdev->desc->enable_mask != BIT(0) || rdev->desc->enable_is_inverted ||
	    rdev->desc->disable_val || rdev->desc->enable_val > 1 ||
	    rdev->desc->fixed_uV != 1800000)
		return -EINVAL;
	ret = regmap_read(rdev->regmap, MT6358_LDO_VCN18_CON0, &before);
	if (ret)
		return ret;
	ret = regmap_read(rdev->regmap, MT6358_LDO_VCN18_CON1, &status);
	if (ret)
		return ret;
	if ((before & 3) != !on || (status >> 14) != (on ? 0 : 3))
		return -EBUSY;
	ret = on ? regulator_enable_regmap(rdev) : regulator_disable_regmap(rdev);
	if (ret)
		return ret;
	ret = regmap_read(rdev->regmap, MT6358_LDO_VCN18_CON0, &after);
	if (ret)
		return ret;
	/* EN/STB проверяются отдельно после выдержки на включение. */
	return after == (before ^ 1) ? 0 : -EUCLEAN;
}
#endif
