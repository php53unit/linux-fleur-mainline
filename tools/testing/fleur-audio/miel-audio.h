/* SPDX-License-Identifier: GPL-2.0-only */
/* Включается владельцем WACS после operations.h. */
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/regulator/driver.h>
#include <linux/regulator/machine.h>
#include "miel-audio-policy.h"

static struct device *miel_audio_root;
static struct platform_device *miel_audio_codec;
static struct regmap *miel_audio_map;
static struct regulator_dev *miel_audio_vaud;
static bool miel_audio_initial_rail;
static bool miel_audio_rail_touched;

/* Общая запись WACS остаётся закрытой для остальных потребителей. */
static int miel_audio_write_locked(u16 reg, u16 value)
{
	u32 idle;
	int ret;

	lockdep_assert_held(&wacs_lock);
	ret = wait_state(0, &idle);
	if (ret)
		return ret;
	wrap_write(BIT(31) | ((u32)(reg >> 1) << 16) | value, WACS2_CMD);
	return wait_state(0, &idle);
}

static int miel_audio_reg_read(void *context, unsigned int reg, unsigned int *val)
{
	u16 value;
	int ret;

	if (!miel_audio_readable(reg))
		return -EPERM;
	guard(mutex)(&wacs_lock);
	ret = pmic_read(reg, &value);
	if (!ret)
		*val = value;
	return ret;
}

static int miel_audio_reg_write(void *context, unsigned int reg, unsigned int val)
{
	unsigned int result;
	u16 old = 0;
	int ret;

	if (!miel_audio_readable(reg))
		return -EPERM;
	guard(mutex)(&wacs_lock);
	if (miel_audio_shared_mask(reg) || miel_audio_protect_mask(reg)) {
		ret = pmic_read(reg, &old);
		if (ret)
			return ret;
	}
	if (!miel_audio_value(reg, old, val, &result))
		return -EPERM;
	ret = miel_audio_write_locked(reg, result);
	if (ret)
		pr_err_ratelimited("miel-audio: write %#x failed: %d\n", reg, ret);
	return ret;
}

static bool miel_audio_accessible(struct device *dev, unsigned int reg)
{
	return miel_audio_readable(reg);
}

static const struct regmap_bus miel_audio_bus = {
	.reg_read = miel_audio_reg_read,
	.reg_write = miel_audio_reg_write,
};

static const struct regmap_config miel_audio_map_config = {
	.reg_bits = 16, .val_bits = 16, .reg_stride = 2,
	.max_register = 0x249e, .cache_type = REGCACHE_NONE,
	.readable_reg = miel_audio_accessible,
	.writeable_reg = miel_audio_accessible,
};

static int miel_audio_rail_get(struct regulator_dev *rdev)
{
	u16 value;
	int ret;

	guard(mutex)(&wacs_lock);
	ret = pmic_read(MT6358_LDO_VAUD28_CON0, &value);
	return ret ? ret : !!(value & 1);
}

static int miel_audio_rail_read_locked(void *context, unsigned int *value)
{
	u16 raw;
	int ret = pmic_read(MT6358_LDO_VAUD28_CON0, &raw);

	if (!ret)
		*value = raw;
	return ret;
}

static int miel_audio_rail_write_locked(void *context, unsigned int value)
{
	/* Даже при тайм-ауте запись могла попасть в PMIC. */
	miel_audio_rail_touched = true;
	return miel_audio_write_locked(MT6358_LDO_VAUD28_CON0, value);
}

static int miel_audio_rail_set(bool enabled)
{
	static const struct miel_audio_rail_io io = {
		.read = miel_audio_rail_read_locked,
		.write = miel_audio_rail_write_locked,
	};

	guard(mutex)(&wacs_lock);
	return miel_audio_rail_update(&io, NULL, enabled);
}

static int miel_audio_restore_rail(void)
{
	int ret;

	if (!miel_audio_rail_touched)
		return 0;
	ret = miel_audio_rail_set(miel_audio_initial_rail);
	if (!ret)
		miel_audio_rail_touched = false;
	else
		pr_err("miel-audio: cannot restore VAUD28: %d\n", ret);
	return ret;
}

static int miel_audio_rail_enable(struct regulator_dev *rdev)
{
	int ret = miel_audio_rail_set(true);

	if (ret)
		miel_audio_restore_rail();
	return ret;
}

static int miel_audio_rail_disable(struct regulator_dev *rdev)
{
	return miel_audio_restore_rail();
}

static const struct regulator_ops miel_audio_rail_ops = {
	.enable = miel_audio_rail_enable,
	.disable = miel_audio_rail_disable,
	.is_enabled = miel_audio_rail_get,
};

static const struct regulator_desc miel_audio_rail_desc = {
	.name = "miel-vaud28", .type = REGULATOR_VOLTAGE,
	.owner = THIS_MODULE, .ops = &miel_audio_rail_ops,
	.n_voltages = 1, .fixed_uV = 2800000,
};

static struct regulator_consumer_supply miel_audio_supply[] = {
	REGULATOR_SUPPLY("Avdd", "mt6358-sound"),
};

static const struct regulator_init_data miel_audio_rail_init = {
	.constraints = {
		.name = "miel-vaud28", .min_uV = 2800000, .max_uV = 2800000,
		.valid_ops_mask = REGULATOR_CHANGE_STATUS,
	},
	.num_consumer_supplies = ARRAY_SIZE(miel_audio_supply),
	.consumer_supplies = miel_audio_supply,
};

static void miel_audio_stop(void)
{
	if (miel_audio_codec) {
		platform_device_unregister(miel_audio_codec);
		miel_audio_codec = NULL;
	}
	miel_audio_restore_rail();
	if (miel_audio_vaud) {
		regulator_unregister(miel_audio_vaud);
		miel_audio_vaud = NULL;
	}
	if (miel_audio_map) {
		regmap_exit(miel_audio_map);
		miel_audio_map = NULL;
	}
	if (miel_audio_root) {
		root_device_unregister(miel_audio_root);
		miel_audio_root = NULL;
	}
}

static int miel_audio_check_protection(void)
{
	static const u16 regs[] = { 0x2408, 0x2414, 0x2416 };
	int i, ret;
	u16 value;

	guard(mutex)(&wacs_lock);
	for (i = 0; i < ARRAY_SIZE(regs); i++) {
		ret = pmic_read(regs[i], &value);
		if (ret)
			return ret;
		if (value & miel_audio_protect_mask(regs[i]))
			return -EPERM;
	}
	return 0;
}

static int miel_audio_start(void)
{
	struct device_node *np;
	struct platform_device *codec;
	struct regulator_config config = {};
	struct device *root;
	struct regmap *map;
	struct regulator_dev *rail;
	int ret;

	/* Без явно добавленного отключённого узла аудиотранспорт не создаётся. */
	np = of_find_node_by_path("/miel-mt6366-codec");
	if (!np)
		return 0;
	if (of_device_is_available(np) ||
	    !of_device_is_compatible(np, "mediatek,mt6366-sound")) {
		of_node_put(np);
		return -EINVAL;
	}
	ret = miel_audio_check_protection();
	if (ret)
		goto put_node;
	ret = miel_audio_rail_get(NULL);
	if (ret < 0)
		goto put_node;
	miel_audio_initial_rail = ret;
	root = root_device_register("miel-audio");
	if (IS_ERR(root)) {
		ret = PTR_ERR(root);
		goto put_node;
	}
	miel_audio_root = root;
	map = regmap_init(root, &miel_audio_bus, NULL, &miel_audio_map_config);
	if (IS_ERR(map)) {
		ret = PTR_ERR(map);
		goto fail;
	}
	miel_audio_map = map;
	config.dev = root;
	config.regmap = map;
	config.init_data = &miel_audio_rail_init;
	rail = regulator_register(root, &miel_audio_rail_desc, &config);
	if (IS_ERR(rail)) {
		ret = PTR_ERR(rail);
		goto fail;
	}
	miel_audio_vaud = rail;
	codec = platform_device_alloc("mt6358-sound", PLATFORM_DEVID_NONE);
	if (!codec) {
		ret = -ENOMEM;
		goto fail;
	}
	codec->dev.parent = root;
	codec->dev.of_node = np;
	ret = platform_device_add(codec);
	if (ret) {
		platform_device_put(codec);
		miel_audio_stop();
		return ret;
	}
	miel_audio_codec = codec;
	return 0;
fail:
	miel_audio_stop();
put_node:
	of_node_put(np);
	return ret;
}
