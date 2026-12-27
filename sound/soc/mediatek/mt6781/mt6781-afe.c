// SPDX-License-Identifier: GPL-2.0-only
/*
 * MT6781 AFE, primary PCM and analog codec path.
 * Register layout and sequencing based on the Xiaomi Fleur kernel.
 */
#include <linux/mfd/syscon.h>
#include <linux/dma-mapping.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/pinctrl/consumer.h>
#include <linux/pm_runtime.h>
#include <linux/regmap.h>
#include <sound/pcm_params.h>
#include <sound/soc.h>

#include "../common/mtk-base-afe.h"
#include "../common/mtk-afe-fe-dai.h"
#include "../common/mtk-afe-platform-driver.h"
#include "mt6781-regs.h"
#include "mt6781-rate.h"

enum { MT6781_DL1, MT6781_VUL12, MT6781_MEMIF_NUM };

struct mt6781_afe {
	struct mtk_base_afe base;
	struct regmap *top;
	struct regmap *infra;
	struct regmap *audio;
	u32 infra_audio, infra_26m, audio_gates;
	u32 audio_parent, intbus_parent;
	bool parents_saved;
	struct pinctrl *pins;
	struct pinctrl_state *mosi_on, *mosi_off;
	struct pinctrl_state *miso_on[2], *miso_off[2];
	struct mutex voice_lock;
	bool voice_on;
	u32 voice_saved[5];
};

static const struct mtk_base_memif_data memifs[] = {
	{
		.id = MT6781_DL1, .name = "DL1",
		.reg_ofs_base = AFE_DL1_BASE, .reg_ofs_cur = AFE_DL1_CUR,
		.reg_ofs_end = AFE_DL1_END,
		.reg_ofs_base_msb = AFE_DL1_BASE_MSB,
		.reg_ofs_cur_msb = AFE_DL1_CUR_MSB,
		.reg_ofs_end_msb = AFE_DL1_END_MSB,
		.fs_reg = AFE_DL1_CON0, .fs_shift = 24, .fs_maskbit = 0xf,
		.mono_reg = AFE_DL1_CON0, .mono_shift = 8,
		.enable_reg = AFE_DAC_CON0, .enable_shift = 4,
		.hd_reg = AFE_DL1_CON0, .hd_shift = 0,
		.agent_disable_reg = -1, .agent_disable_shift = -1,
		.hd_align_reg = -1,
	},
	{
		.id = MT6781_VUL12, .name = "VUL12",
		.reg_ofs_base = AFE_VUL12_BASE, .reg_ofs_cur = AFE_VUL12_CUR,
		.reg_ofs_end = AFE_VUL12_END,
		.reg_ofs_base_msb = AFE_VUL12_BASE_MSB,
		.reg_ofs_cur_msb = AFE_VUL12_CUR_MSB,
		.reg_ofs_end_msb = AFE_VUL12_END_MSB,
		.fs_reg = AFE_VUL12_CON0, .fs_shift = 24, .fs_maskbit = 0xf,
		.mono_reg = AFE_VUL12_CON0, .mono_shift = 8,
		.enable_reg = AFE_DAC_CON0, .enable_shift = 31,
		.hd_reg = AFE_VUL12_CON0, .hd_shift = 0,
		.agent_disable_reg = -1, .agent_disable_shift = -1,
		.hd_align_reg = -1,
	},
};

#define MT6781_IRQ(_id, _cnt, _shift) { \
	.id = (_id), .irq_cnt_reg = (_cnt), .irq_cnt_shift = 0, \
	.irq_cnt_maskbit = 0x3ffff, .irq_fs_reg = AFE_IRQ_MCU_CON1, \
	.irq_fs_shift = (_shift) * 4, .irq_fs_maskbit = 0xf, \
	.irq_en_reg = AFE_IRQ_MCU_CON0, .irq_en_shift = (_shift), \
	.irq_clr_reg = AFE_IRQ_MCU_CLR, .irq_clr_shift = (_shift), \
	.irq_status_shift = (_shift), \
}

static const struct mtk_base_irq_data irqs[] = {
	MT6781_IRQ(0, AFE_IRQ_MCU_CNT0, 0),
	MT6781_IRQ(1, AFE_IRQ_MCU_CNT1, 1),
};

/* AFE memif и IRQ используют одинаковое кодирование частоты. */
static int mt6781_rate(struct snd_pcm_substream *substream, unsigned int rate)
{
	int code = mt6781_rate_code(rate);

	return code < 0 ? -EINVAL : code;
}

/* Xiaomi выбирает 26 МГц для audio и intbus перед включением AFE. */
#define AUDIO_GATE_MASK (BIT(2) | GENMASK(27, 24))
#define INFRA_AUDIO BIT(25)
#define INFRA_AUDIO_26M BIT(4)
#define AUDIO_PARENT_MASK (3U << 24)
#define INTBUS_PARENT_MASK 3U

/* TOPCKGEN имеет отдельные регистры SET/CLR и импульс обновления mux. */
static int mt6781_set_parent(struct mt6781_afe *priv, unsigned int cfg,
			     u32 mask, u32 value, unsigned int update)
{
	u32 actual;
	int ret;

	ret = regmap_write(priv->top, cfg + 8, mask);
	if (!ret && (value & mask))
		ret = regmap_write(priv->top, cfg + 4, value & mask);
	if (!ret)
		ret = regmap_write(priv->top, 4, BIT(update));
	if (!ret)
		ret = regmap_read(priv->top, cfg, &actual);
	if (!ret && (actual & mask) != (value & mask))
		ret = -EIO;
	return ret;
}

static void mt6781_restore_parents(struct mt6781_afe *priv)
{
	u32 value;

	if (!priv->parents_saved)
		return;
	/* Не перезаписываем источник, если его уже сменил другой владелец. */
	if (!regmap_read(priv->top, 0x80, &value) &&
	    !(value & INTBUS_PARENT_MASK) &&
	    mt6781_set_parent(priv, 0x80, INTBUS_PARENT_MASK,
			      priv->intbus_parent, 16))
		dev_warn(priv->base.dev, "Не удалось вернуть источник аудиошины\n");
	if (!regmap_read(priv->top, 0x70, &value) &&
	    !(value & AUDIO_PARENT_MASK) &&
	    mt6781_set_parent(priv, 0x70, AUDIO_PARENT_MASK,
			      priv->audio_parent, 15))
		dev_warn(priv->base.dev, "Не удалось вернуть источник аудио\n");
	priv->parents_saved = false;
}

static void mt6781_restore_gates(struct mt6781_afe *priv)
{
	regmap_update_bits(priv->audio, 0, AUDIO_GATE_MASK, priv->audio_gates);
	if (priv->infra_26m)
		regmap_write(priv->infra, 0xa4, priv->infra_26m);
	if (priv->infra_audio)
		regmap_write(priv->infra, 0x88, priv->infra_audio);
}

static int mt6781_resume(struct device *dev)
{
	struct mtk_base_afe *afe = dev_get_drvdata(dev);
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);
	u32 value;
	int ret;

	ret = regmap_read(priv->top, 0x70, &value);
	if (ret)
		return ret;
	priv->audio_parent = value & AUDIO_PARENT_MASK;
	ret = regmap_read(priv->top, 0x80, &value);
	if (ret)
		return ret;
	priv->intbus_parent = value & INTBUS_PARENT_MASK;
	if (priv->intbus_parent == 3)
		return -EINVAL;
	ret = regmap_read(priv->infra, 0x94, &value);
	if (ret)
		return ret;
	priv->infra_audio = value & INFRA_AUDIO;
	ret = regmap_read(priv->infra, 0xac, &value);
	if (ret)
		return ret;
	priv->infra_26m = value & INFRA_AUDIO_26M;
	ret = regmap_read(priv->audio, 0, &value);
	if (ret)
		return ret;
	priv->audio_gates = value & AUDIO_GATE_MASK;

	/* Xiaomi выбирает 26 МГц для обоих mux на время работы AFE. */
	priv->parents_saved = true;
	ret = 0;
	if (priv->audio_parent)
		ret = mt6781_set_parent(priv, 0x70, AUDIO_PARENT_MASK, 0, 15);
	if (!ret && priv->intbus_parent)
		ret = mt6781_set_parent(priv, 0x80, INTBUS_PARENT_MASK, 0, 16);
	if (ret) {
		mt6781_restore_parents(priv);
		return ret;
	}
	ret = regmap_write(priv->infra, 0x8c, INFRA_AUDIO);
	if (!ret)
		ret = regmap_write(priv->infra, 0xa8, INFRA_AUDIO_26M);
	if (!ret)
		ret = regmap_update_bits(priv->audio, 0, AUDIO_GATE_MASK, 0);
	if (!ret)
		ret = regmap_update_bits(afe->regmap, AFE_DAC_CON0, BIT(0), BIT(0));
	if (ret) {
		mt6781_restore_gates(priv);
		mt6781_restore_parents(priv);
	}
	return ret;
}

static int mt6781_suspend(struct device *dev)
{
	struct mtk_base_afe *afe = dev_get_drvdata(dev);
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);

	regmap_update_bits(afe->regmap, AFE_ADDA_UL_DL_CON0, BIT(0), 0);
	regmap_update_bits(afe->regmap, AFE_DAC_CON0, BIT(0), 0);
	mt6781_restore_gates(priv);
	mt6781_restore_parents(priv);
	return 0;
}

static int mt6781_pins(struct mt6781_afe *priv, int stream, bool on)
{
	int ret;

	if (stream == SNDRV_PCM_STREAM_PLAYBACK)
		return pinctrl_select_state(priv->pins, on ? priv->mosi_on : priv->mosi_off);
	ret = pinctrl_select_state(priv->pins, on ? priv->miso_on[0] : priv->miso_off[0]);
	if (ret)
		return ret;
	ret = pinctrl_select_state(priv->pins, on ? priv->miso_on[1] : priv->miso_off[1]);
	if (ret && on)
		pinctrl_select_state(priv->pins, priv->miso_off[0]);
	return ret;
}

static int mt6781_startup(struct snd_pcm_substream *s, struct snd_soc_dai *dai)
{
	struct mtk_base_afe *afe = snd_soc_dai_get_drvdata(dai);
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);
	int ret = pm_runtime_resume_and_get(afe->dev);

	if (ret < 0)
		return ret;
	ret = mt6781_pins(priv, s->stream, true);
	if (ret)
		goto put;
	ret = mtk_afe_fe_startup(s, dai);
	if (!ret)
		return 0;
	afe->memif[dai->id].substream = NULL;
	mt6781_pins(priv, s->stream, false);
put:
	pm_runtime_put_sync(afe->dev);
	return ret;
}

static void mt6781_shutdown(struct snd_pcm_substream *s, struct snd_soc_dai *dai)
{
	struct mtk_base_afe *afe = snd_soc_dai_get_drvdata(dai);
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);

	mtk_afe_fe_shutdown(s, dai);
	mt6781_pins(priv, s->stream, false);
	pm_runtime_put_sync(afe->dev);
}

static int mt6781_hw_params(struct snd_pcm_substream *s,
			    struct snd_pcm_hw_params *params,
			    struct snd_soc_dai *dai)
{
	struct mtk_base_afe *afe = snd_soc_dai_get_drvdata(dai);
	unsigned int rate = params_rate(params);
	int ret;

	/* Протокол MTKAIF 1 используется для MT6366 в штатном ядре. */
	/* Не сбрасываем RX FIFO при открытии одновременного воспроизведения. */
	ret = regmap_update_bits(afe->regmap, AFE_AUD_PAD_TOP, 0xfe, 0x30);
	if (ret)
		return ret;
	ret = regmap_write(afe->regmap, AFE_ADDA_MTKAIF_CFG0, 0);
	if (ret)
		return ret;
	ret = mtk_afe_fe_hw_params(s, params, dai);
	if (ret)
		return ret;

	/* Маршруты DL1 -> ADDA и ADDA -> VUL12 соответствуют Xiaomi. */
	if (s->stream == SNDRV_PCM_STREAM_PLAYBACK) {
		ret = regmap_update_bits(afe->regmap, AFE_CONN3, BIT(5), BIT(5));
		if (ret)
			return ret;
		ret = regmap_update_bits(afe->regmap, AFE_CONN4, BIT(6), BIT(6));
		if (ret)
			return ret;
		/* В ADDA код частоты отличается от кода memif. */
		switch (rate) {
		case 8000: rate = 0; break;
		case 11025: rate = 1; break;
		case 12000: rate = 2; break;
		case 16000: rate = 3; break;
		case 22050: rate = 4; break;
		case 24000: rate = 5; break;
		case 32000: rate = 6; break;
		case 44100: rate = 7; break;
		case 48000: rate = 8; break;
		default: return -EINVAL;
		}
		ret = regmap_write(afe->regmap, AFE_ADDA_PREDIS_CON0, 0);
		if (ret)
			return ret;
		ret = regmap_write(afe->regmap, AFE_ADDA_PREDIS_CON1, 0);
		if (ret)
			return ret;
		ret = regmap_write(afe->regmap, AFE_ADDA_DL_SRC2_CON0,
				   (rate << 28) | (3 << 24) | BIT(12) |
				   BIT(11) | BIT(1) |
				   ((params_rate(params) == 8000 ||
				     params_rate(params) == 16000) ? BIT(5) : 0));
		if (ret)
			return ret;
		ret = regmap_write(afe->regmap, AFE_ADDA_DL_SRC2_CON1, 0xf74f0000);
		if (ret)
			return ret;
		/* Настройка модулятора соответствует режиму второго порядка Xiaomi. */
		ret = regmap_update_bits(afe->regmap, AFE_ADDA_DL_SDM_DCCOMP_CON,
					 0x1000003f, 0x1d);
		if (ret)
			return ret;
		ret = regmap_update_bits(afe->regmap, AFE_ADDA_DL_SDM_DITHER_CON,
					 BIT(20), BIT(20));
		if (ret)
			return ret;
		return regmap_write(afe->regmap, AFE_ADDA_DL_SDM_AUTO_RESET_CON,
				    0x80190000);
	}

	ret = regmap_update_bits(afe->regmap, AFE_CONN21, BIT(3), BIT(3));
	if (ret)
		return ret;
	ret = regmap_update_bits(afe->regmap, AFE_CONN22, BIT(4), BIT(4));
	if (ret)
		return ret;
	ret = regmap_update_bits(afe->regmap, AFE_ADDA_TOP_CON0, BIT(0), 0);
	if (ret)
		return ret;
	ret = regmap_update_bits(afe->regmap, AFE_ADDA_MTKAIF_RX_CFG0, BIT(0), 0);
	if (ret)
		return ret;
	/* Аналоговый вход использует 8/16/32/48 кГц. */
	switch (rate) {
	case 8000: rate = 0; break;
	case 16000: rate = 1; break;
	case 32000: rate = 2; break;
	case 48000: rate = 3; break;
	default: return -EINVAL;
	}
	/* Коэффициенты фильтра взяты из настройки аналогового входа Xiaomi. */
	{
		static const struct reg_sequence iir[] = {
			{ AFE_ADDA_IIR_COEF_02_01, 0 },
			{ AFE_ADDA_IIR_COEF_04_03, 0x00003fb8 },
			{ AFE_ADDA_IIR_COEF_06_05, 0x3fb80000 },
			{ AFE_ADDA_IIR_COEF_08_07, 0x3fb80000 },
			{ AFE_ADDA_IIR_COEF_10_09, 0x0000c048 },
		};

		ret = regmap_multi_reg_write(afe->regmap, iir, ARRAY_SIZE(iir));
		if (ret)
			return ret;
	}
	return regmap_write(afe->regmap, AFE_ADDA_UL_SRC_CON0, (rate << 17) | BIT(10));
}

static int mt6781_trigger(struct snd_pcm_substream *s, int cmd,
			  struct snd_soc_dai *dai)
{
	struct mtk_base_afe *afe = snd_soc_dai_get_drvdata(dai);
	unsigned int reg = s->stream == SNDRV_PCM_STREAM_PLAYBACK ?
		AFE_ADDA_DL_SRC2_CON0 : AFE_ADDA_UL_SRC_CON0;
	int ret;

	switch (cmd) {
	case SNDRV_PCM_TRIGGER_START:
	case SNDRV_PCM_TRIGGER_RESUME:
		ret = regmap_update_bits(afe->regmap, AFE_ADDA_UL_DL_CON0,
					 BIT(0), BIT(0));
		if (ret)
			return ret;
		ret = regmap_update_bits(afe->regmap, reg, BIT(0), BIT(0));
		if (ret)
			return ret;
		ret = regmap_update_bits(afe->regmap, AFE_IRQ_MCU_EN,
					 BIT(afe->memif[dai->id].irq_usage),
					 BIT(afe->memif[dai->id].irq_usage));
		if (ret)
			return ret;
		/* Xiaomi включает приёмный FIFO только для потока захвата. */
		if (s->stream == SNDRV_PCM_STREAM_CAPTURE) {
			ret = regmap_update_bits(afe->regmap, AFE_AUD_PAD_TOP, BIT(0), BIT(0));
			if (ret) {
				regmap_update_bits(afe->regmap, reg, BIT(0), 0);
				return ret;
			}
		}
		ret = mtk_afe_fe_trigger(s, cmd, dai);
		if (ret) {
			if (s->stream == SNDRV_PCM_STREAM_CAPTURE)
				regmap_update_bits(afe->regmap, AFE_AUD_PAD_TOP, BIT(0), 0);
			regmap_update_bits(afe->regmap, AFE_IRQ_MCU_EN,
					   BIT(afe->memif[dai->id].irq_usage), 0);
			regmap_update_bits(afe->regmap, reg, BIT(0), 0);
			return ret;
		}
		return 0;
	case SNDRV_PCM_TRIGGER_STOP:
	case SNDRV_PCM_TRIGGER_SUSPEND:
		ret = mtk_afe_fe_trigger(s, cmd, dai);
		if (s->stream == SNDRV_PCM_STREAM_CAPTURE)
			regmap_update_bits(afe->regmap, AFE_AUD_PAD_TOP, BIT(0), 0);
		regmap_update_bits(afe->regmap, AFE_IRQ_MCU_EN,
				   BIT(afe->memif[dai->id].irq_usage), 0);
		regmap_update_bits(afe->regmap, reg, BIT(0), 0);
		/* Общий ADDA остаётся включённым для второго направления. */
		return ret;
	default:
		return -EINVAL;
	}
}

static const struct snd_soc_dai_ops dai_ops = {
	.startup = mt6781_startup, .shutdown = mt6781_shutdown,
	.hw_params = mt6781_hw_params, .hw_free = mtk_afe_fe_hw_free,
	.prepare = mtk_afe_fe_prepare, .trigger = mt6781_trigger,
};

#define MT6781_RATES (SNDRV_PCM_RATE_8000 | SNDRV_PCM_RATE_16000 | \
		      SNDRV_PCM_RATE_32000 | SNDRV_PCM_RATE_48000)

static struct snd_soc_dai_driver dais[] = {
	{
		.name = "DL1", .id = MT6781_DL1,
		.playback = { .stream_name = "DL1", .channels_min = 1,
			.channels_max = 2, .rates = MT6781_RATES,
			.formats = SNDRV_PCM_FMTBIT_S16_LE },
		.ops = &dai_ops,
	}, {
		.name = "VUL12", .id = MT6781_VUL12,
		.capture = { .stream_name = "VUL12", .channels_min = 1,
			.channels_max = 2, .rates = MT6781_RATES,
			.formats = SNDRV_PCM_FMTBIT_S16_LE },
		.ops = &dai_ops,
	},
};

/* PCM2: MD1 -> ADDA DL, ADDA UL -> MD1. Остальные биты микшера не трогаем. */
static const struct {
	unsigned int reg, mask;
} voice_regs[] = {
	{ PCM2_INTF_CON, 0xffffffff },
	{ AFE_CONN3, BIT(14) },
	{ AFE_CONN4, BIT(14) },
	{ AFE_CONN17, BIT(3) },
	{ AFE_CONN18, BIT(4) },
};

static int mt6781_voice_get(struct snd_kcontrol *kcontrol,
			    struct snd_ctl_elem_value *value)
{
	struct mtk_base_afe *afe = snd_soc_component_get_drvdata(
					  snd_soc_kcontrol_component(kcontrol));
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);

	mutex_lock(&priv->voice_lock);
	value->value.integer.value[0] = priv->voice_on;
	mutex_unlock(&priv->voice_lock);
	return 0;
}

static int mt6781_voice_put(struct snd_kcontrol *kcontrol,
			    struct snd_ctl_elem_value *value)
{
	struct mtk_base_afe *afe = snd_soc_component_get_drvdata(
					  snd_soc_kcontrol_component(kcontrol));
	struct mt6781_afe *priv = container_of(afe, struct mt6781_afe, base);
	bool enable = !!value->value.integer.value[0];
	u32 readback, wanted;
	bool keep_power = false;
	int i, ret, rollback_ret;

	if (enable) {
		ret = pm_runtime_resume_and_get(afe->dev);
		if (ret < 0)
			return ret;
	}
	mutex_lock(&priv->voice_lock);
	if (priv->voice_on == enable) {
		ret = 0;
		goto done;
	}
	if (enable) {
		for (i = 0; i < ARRAY_SIZE(voice_regs); i++) {
			ret = regmap_read(afe->regmap, voice_regs[i].reg,
					  &priv->voice_saved[i]);
			if (ret)
				goto done;
		}
		/* Другой владелец PCM2 не должен быть вытеснен. */
		if (priv->voice_saved[0] & BIT(0)) {
			ret = -EBUSY;
			goto done;
		}
		/* Штатные PCM B, AFIFO, 32 цикла и 16 кГц для MD1. */
		ret = regmap_write(afe->regmap, PCM2_INTF_CON, 0x4e);
		if (ret)
			goto rollback;
		for (i = 1; i < ARRAY_SIZE(voice_regs); i++) {
			ret = regmap_update_bits(afe->regmap, voice_regs[i].reg,
						 voice_regs[i].mask, voice_regs[i].mask);
			if (ret)
				goto rollback;
			ret = regmap_read(afe->regmap, voice_regs[i].reg, &readback);
			if (ret || !(readback & voice_regs[i].mask)) {
				ret = ret ?: -EIO;
				goto rollback;
			}
		}
		ret = regmap_write(afe->regmap, PCM2_INTF_CON, 0x4f);
		if (ret)
			goto rollback;
		ret = regmap_read(afe->regmap, PCM2_INTF_CON, &readback);
		if (ret || readback != 0x4f) {
			ret = ret ?: -EIO;
			goto rollback;
		}
		priv->voice_on = true;
		ret = 1;
		goto done;
	}

	/* Сначала останавливаем PCM2, затем возвращаем только свои линии. */
	ret = regmap_update_bits(afe->regmap, PCM2_INTF_CON, BIT(0), 0);
	if (ret)
		goto done;
	for (i = 1; i < ARRAY_SIZE(voice_regs); i++) {
		wanted = priv->voice_saved[i] & voice_regs[i].mask;
		ret = regmap_update_bits(afe->regmap, voice_regs[i].reg,
					 voice_regs[i].mask, wanted);
		if (ret)
			goto done;
	}
	ret = regmap_write(afe->regmap, PCM2_INTF_CON, priv->voice_saved[0]);
	if (ret)
		goto done;
	priv->voice_on = false;
	ret = 1;
	goto done;

rollback:
	rollback_ret = regmap_update_bits(afe->regmap, PCM2_INTF_CON,
					   BIT(0), 0);
	for (i = 1; i < ARRAY_SIZE(voice_regs); i++)
		if (regmap_update_bits(afe->regmap, voice_regs[i].reg,
				       voice_regs[i].mask,
				       priv->voice_saved[i] & voice_regs[i].mask))
			rollback_ret = -EIO;
	if (regmap_write(afe->regmap, PCM2_INTF_CON, priv->voice_saved[0]))
		rollback_ret = -EIO;
	if (rollback_ret) {
		/* Сохраняем питание для повторного отключения при сбое отката. */
		priv->voice_on = true;
		keep_power = true;
		dev_err(afe->dev, "Не удалось восстановить PCM2 после ошибки\n");
	}
done:
	mutex_unlock(&priv->voice_lock);
	if (!enable && ret == 1)
		pm_runtime_put_sync(afe->dev);
	if (enable && ret != 1 && !keep_power)
		pm_runtime_put_sync(afe->dev);
	return ret;
}

static const struct snd_kcontrol_new voice_controls[] = {
	SOC_SINGLE_BOOL_EXT("MD1 Voice Route", 0,
			    mt6781_voice_get, mt6781_voice_put),
};

static const struct snd_soc_component_driver component = {
	.name = "mt6781-afe",
	.controls = voice_controls,
	.num_controls = ARRAY_SIZE(voice_controls),
};

static const struct snd_pcm_hardware hardware = {
	.info = SNDRV_PCM_INFO_MMAP | SNDRV_PCM_INFO_MMAP_VALID |
		SNDRV_PCM_INFO_INTERLEAVED,
	.formats = SNDRV_PCM_FMTBIT_S16_LE,
	.period_bytes_min = 256, .period_bytes_max = 196608,
	.periods_min = 2, .periods_max = 256, .buffer_bytes_max = 393216,
};

static const struct regmap_config reg_config = {
	.reg_bits = 32, .val_bits = 32, .reg_stride = 4,
	.max_register = 0x1ffc, .fast_io = true,
};

static irqreturn_t mt6781_irq(int irq, void *data)
{
	struct mtk_base_afe *afe = data;
	unsigned int status, enabled;
	int i;

	if (pm_runtime_get_if_in_use(afe->dev) <= 0)
		return IRQ_NONE;
	if (regmap_read(afe->regmap, AFE_IRQ_MCU_STATUS, &status) ||
	    regmap_read(afe->regmap, AFE_IRQ_MCU_EN, &enabled)) {
		pm_runtime_put(afe->dev);
		return IRQ_NONE;
	}
	status &= enabled & 3;
	for (i = 0; i < afe->memif_size; i++) {
		struct mtk_base_afe_memif *m = &afe->memif[i];

		if (m->substream && m->irq_usage >= 0 &&
		    (status & BIT(m->irq_usage)))
			snd_pcm_period_elapsed(m->substream);
	}
	if (status)
		regmap_write(afe->regmap, AFE_IRQ_MCU_CLR, status);
	pm_runtime_put(afe->dev);
	return status ? IRQ_HANDLED : IRQ_NONE;
}

static int mt6781_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct mt6781_afe *priv;
	struct mtk_base_afe *afe;
	void __iomem *base;
	int i, irq, ret;

	priv = devm_kzalloc(dev, sizeof(*priv), GFP_KERNEL);
	if (!priv)
		return -ENOMEM;
	afe = &priv->base;
	afe->dev = dev;
	platform_set_drvdata(pdev, afe);
	ret = dma_set_mask_and_coherent(dev, DMA_BIT_MASK(32));
	if (ret)
		return ret;
	base = devm_platform_ioremap_resource(pdev, 0);
	if (IS_ERR(base))
		return PTR_ERR(base);
	afe->regmap = devm_regmap_init_mmio(dev, base, &reg_config);
	if (IS_ERR(afe->regmap))
		return PTR_ERR(afe->regmap);
	priv->top = syscon_regmap_lookup_by_phandle(dev->of_node, "miel,topckgen");
	if (IS_ERR(priv->top))
		return PTR_ERR(priv->top);
	priv->infra = syscon_regmap_lookup_by_phandle(dev->of_node, "miel,infracfg");
	if (IS_ERR(priv->infra))
		return PTR_ERR(priv->infra);
	priv->audio = syscon_regmap_lookup_by_phandle(dev->of_node, "miel,audiosys");
	if (IS_ERR(priv->audio))
		return PTR_ERR(priv->audio);

	priv->pins = devm_pinctrl_get(dev);
	if (IS_ERR(priv->pins))
		return dev_err_probe(dev, PTR_ERR(priv->pins), "Нет аудиоконтактов\n");
#define LOOKUP(_field, _name) do { \
	priv->_field = pinctrl_lookup_state(priv->pins, _name); \
	if (IS_ERR(priv->_field)) \
		return dev_err_probe(dev, PTR_ERR(priv->_field), "Нет состояния %s\n", _name); \
} while (0)
	LOOKUP(mosi_on, "aud_dat_mosi_on");
	LOOKUP(mosi_off, "aud_dat_mosi_off");
	LOOKUP(miso_on[0], "aud_dat_miso0_on");
	LOOKUP(miso_off[0], "aud_dat_miso0_off");
	LOOKUP(miso_on[1], "aud_dat_miso1_on");
	LOOKUP(miso_off[1], "aud_dat_miso1_off");
#undef LOOKUP

	afe->memif_size = ARRAY_SIZE(memifs);
	afe->memif = devm_kcalloc(dev, afe->memif_size, sizeof(*afe->memif), GFP_KERNEL);
	afe->irqs_size = ARRAY_SIZE(irqs);
	afe->irqs = devm_kcalloc(dev, afe->irqs_size, sizeof(*afe->irqs), GFP_KERNEL);
	if (!afe->memif || !afe->irqs)
		return -ENOMEM;
	for (i = 0; i < afe->memif_size; i++) {
		afe->memif[i].data = &memifs[i];
		afe->memif[i].irq_usage = -1;
	}
	for (i = 0; i < afe->irqs_size; i++)
		afe->irqs[i].irq_data = &irqs[i];
	mutex_init(&afe->irq_alloc_lock);
	mutex_init(&priv->voice_lock);
	afe->mtk_afe_hardware = &hardware;
	afe->memif_fs = mt6781_rate;
	afe->irq_fs = mt6781_rate;
	afe->preallocate_buffers = true;
	irq = platform_get_irq(pdev, 0);
	if (irq < 0)
		return irq;
	ret = devm_request_irq(dev, irq, mt6781_irq, 0, dev_name(dev), afe);
	if (ret)
		return ret;

	pm_runtime_enable(dev);
	ret = devm_snd_soc_register_component(dev, &mtk_afe_pcm_platform, NULL, 0);
	if (!ret)
		ret = devm_snd_soc_register_component(dev, &component, dais, ARRAY_SIZE(dais));
	if (ret)
		pm_runtime_disable(dev);
	return ret;
}

static void mt6781_remove(struct platform_device *pdev)
{
	pm_runtime_disable(&pdev->dev);
}

static const struct dev_pm_ops mt6781_pm_ops = {
	RUNTIME_PM_OPS(mt6781_suspend, mt6781_resume, NULL)
};

static const struct of_device_id mt6781_of_match[] = {
	{ .compatible = "xiaomi,miel-mt6781-afe" }, {}
};
MODULE_DEVICE_TABLE(of, mt6781_of_match);

static struct platform_driver mt6781_driver = {
	.probe = mt6781_probe, .remove = mt6781_remove,
	.driver = { .name = "miel-mt6781-afe",
		.of_match_table = mt6781_of_match, .pm = pm_ptr(&mt6781_pm_ops) },
};
module_platform_driver(mt6781_driver);
MODULE_DESCRIPTION("MT6781 primary audio AFE");
MODULE_LICENSE("GPL");
