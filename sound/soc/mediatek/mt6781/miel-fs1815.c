// SPDX-License-Identifier: GPL-2.0-only
// Управление усилителями FS1815 платы Miel по заводскому набору K7S.
#include <linux/delay.h>
#include <linux/firmware.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/regmap.h>
#include <sound/soc.h>
#include "miel-fsm.h"

struct miel_amp {
	struct regmap *map;
	struct gpio_desc *reset;
	const struct firmware *fw;
	struct miel_fsm_view preset;
	bool on;
};

static int miel_amp_table(struct miel_amp *a, bool scene)
{
	const unsigned char *p = scene ? a->preset.scene : a->preset.common;
	unsigned int count = scene ? a->preset.scene_count : a->preset.common_count;
	unsigned int i, word, reg, pos, len, value, mask;
	int ret;

	for (i = 0; i < count; i++, p += scene ? 6 : 4) {
		const unsigned char *r = p;

		/* Музыкальная сцена соответствует младшему биту. */
		if (scene) {
			if (!(miel_le16(p) & 1))
				continue;
			r += 2;
		}
		word = miel_le16(r);
		reg = word & 255;
		pos = (word >> 8) & 15;
		len = word >> 12;
		value = miel_le16(r + 2);
		if (!pos && len == 15)
			ret = regmap_write(a->map, reg, value);
		else {
			mask = ((1U << (len + 1)) - 1) << pos;
			ret = regmap_update_bits(a->map, reg, mask, value << pos);
		}
		if (ret)
			return ret;
	}
	return 0;
}

static int miel_amp_standby(struct miel_amp *a)
{
	int ret, second;

	ret = regmap_write(a->map, 0x10, 1);
	second = regmap_write(a->map, 0x11, 0);
	msleep(10);
	return ret ? ret : second;
}

static int miel_amp_configure(struct miel_amp *a)
{
	unsigned int value;
	int ret;

	/* Программный сброс и проверка готовности до загрузки настроек. */
	ret = regmap_write(a->map, 0x10, 2);
	if (ret)
		return ret;
	regmap_read(a->map, 0x10, &value);
	msleep(15);
	ret = regmap_write(a->map, 0x10, 1);
	if (ret)
		return ret;
	ret = regmap_read(a->map, 0x0e, &value);
	if (ret || (value != 3 && value != 0x0300))
		return ret ? ret : -EIO;
	ret = regmap_write(a->map, 0x14, a->preset.tcoef << 1);
	if (!ret)
		ret = miel_amp_table(a, false);
	if (!ret)
		ret = miel_amp_table(a, true);
	if (!ret)
		ret = miel_amp_standby(a);
	if (!ret)
		ret = regmap_write(a->map, 0x11, 0x008f);
	if (!ret)
		ret = regmap_write(a->map, 0x10, 0);
	if (ret)
		return ret;
	msleep(10);
	/* SSEND подтверждает запуск преобразователя после снятия сброса. */
	return regmap_read_poll_timeout(a->map, 0x20, value, value & BIT(15),
					1000, 30000);
}

#include "miel-fs1815-power.h"

static int miel_amp_event(struct snd_soc_dapm_widget *w,
			  struct snd_kcontrol *k, int event)
{
	struct snd_soc_component *c = snd_soc_dapm_to_component(w->dapm);
	struct miel_amp *a = snd_soc_component_get_drvdata(c);

	if (event == SND_SOC_DAPM_POST_PMU)
		return miel_amp_on(a);
	if (event == SND_SOC_DAPM_PRE_PMD)
		return miel_amp_off(a);
	return 0;
}

#define MIEL_AMP_WIDGET(n) \
	SND_SOC_DAPM_PGA_E("Miel Amp " n, SND_SOC_NOPM, 0, 0, NULL, 0, \
			  miel_amp_event, SND_SOC_DAPM_POST_PMU | SND_SOC_DAPM_PRE_PMD)

static const struct snd_soc_dapm_widget amp34_widgets[] = { MIEL_AMP_WIDGET("34") };
static const struct snd_soc_dapm_widget amp35_widgets[] = { MIEL_AMP_WIDGET("35") };
static const struct snd_soc_component_driver amp34_component = {
	.dapm_widgets = amp34_widgets, .num_dapm_widgets = ARRAY_SIZE(amp34_widgets),
};
static const struct snd_soc_component_driver amp35_component = {
	.dapm_widgets = amp35_widgets, .num_dapm_widgets = ARRAY_SIZE(amp35_widgets),
};

static const struct regmap_config miel_amp_regmap = {
	.reg_bits = 8, .val_bits = 16, .val_format_endian = REGMAP_ENDIAN_BIG,
	.cache_type = REGCACHE_NONE,
};

static void miel_amp_release(void *data)
{
	struct miel_amp *a = data;

	if (a->on)
		miel_amp_off(a);
	release_firmware(a->fw);
}

static int miel_amp_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct miel_amp *a;
	unsigned int id, rev;
	int ret;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    (client->addr != 0x34 && client->addr != 0x35))
		return -ENODEV;
	a = devm_kzalloc(dev, sizeof(*a), GFP_KERNEL);
	if (!a)
		return -ENOMEM;
	a->map = devm_regmap_init_i2c(client, &miel_amp_regmap);
	if (IS_ERR(a->map))
		return PTR_ERR(a->map);
	ret = regmap_read(a->map, 1, &id);
	if (!ret)
		ret = regmap_read(a->map, 2, &rev);
	/* Для других ревизий нужна отдельная проверка таблиц. */
	if (ret || (id & 255) != 0x12 || rev != 0x13)
		return dev_err_probe(dev, ret ? ret : -ENODEV, "неподдерживаемый усилитель\n");
	ret = request_firmware(&a->fw, "miel/fs1815.fsm", dev);
	if (ret)
		return dev_err_probe(dev, ret, "нет заводских настроек\n");
	if (miel_fsm_parse(a->fw->data, a->fw->size, client->addr, &a->preset)) {
		release_firmware(a->fw);
		return dev_err_probe(dev, -EINVAL, "неверный набор K7S\n");
	}
	/* В штатном DT Xiaomi fsm,rst-gpio задан без инверсии. */
	a->reset = devm_gpiod_get(dev, "fsm,rst", GPIOD_OUT_LOW);
	if (IS_ERR(a->reset) || gpiod_is_active_low(a->reset)) {
		ret = IS_ERR(a->reset) ? PTR_ERR(a->reset) : -EINVAL;
		release_firmware(a->fw);
		return dev_err_probe(dev, ret, "недоступна линия сброса FS1815\n");
	}
	ret = devm_add_action_or_reset(dev, miel_amp_release, a);
	if (ret)
		return ret;
	i2c_set_clientdata(client, a);
	return devm_snd_soc_register_component(dev,
		client->addr == 0x34 ? &amp34_component : &amp35_component, NULL, 0);
}

static const struct of_device_id miel_amp_match[] = {
	{ .compatible = "xiaomi,miel-fs1815" },
	{ .compatible = "foursemi,fs16xx" }, {}
};
MODULE_DEVICE_TABLE(of, miel_amp_match);
static struct i2c_driver miel_amp_driver = {
	.driver = { .name = "miel-fs1815", .of_match_table = miel_amp_match },
	.probe = miel_amp_probe,
};
module_i2c_driver(miel_amp_driver);
MODULE_FIRMWARE("miel/fs1815.fsm");
MODULE_DESCRIPTION("Miel FS1815 speaker amplifiers");
MODULE_LICENSE("GPL");
