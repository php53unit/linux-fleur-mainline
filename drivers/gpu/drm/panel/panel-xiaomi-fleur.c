// SPDX-License-Identifier: GPL-2.0-only
/*
 * Copyright (c) 2026 Thomas <git@dinolek.me>
 * Copyright (c) 2015 MediaTek Inc. (panel initialization sequences)
 */

#include <linux/backlight.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_graph.h>
#include <linux/regulator/consumer.h>

#include <drm/drm_mipi_dsi.h>
#include <drm/drm_panel.h>
#include <drm/drm_modes.h>

struct fleur_panel {
	struct drm_panel panel;
	struct device *dev;
	struct gpio_desc *reset_gpio;
	struct gpio_desc *vddi_enable;
	struct gpio_desc *vci_enable;
	bool prepared;
	bool enabled;
};

static inline struct fleur_panel *to_fleur_panel(struct drm_panel *panel)
{
	return container_of(panel, struct fleur_panel, panel);
}

static int fleur_panel_init(struct fleur_panel *ctx);
static int fleur_panel_unprepare(struct drm_panel *panel);

static int fleur_panel_prepare(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	u8 power_mode;
	int ret;

	if (ctx->prepared)
		return 0;

	/* На miel загрузчик может оставить панель включённой. Снимаем питание
	 * перед повторной инициализацией, чтобы сброс не зависел от прошлой загрузки.
	 */
	if (of_machine_is_compatible("xiaomi,miel")) {
		if (ctx->reset_gpio)
			gpiod_set_value_cansleep(ctx->reset_gpio, 0);
		if (ctx->vci_enable)
			gpiod_set_value_cansleep(ctx->vci_enable, 0);
		if (ctx->vddi_enable)
			gpiod_set_value_cansleep(ctx->vddi_enable, 0);
		msleep(50);
	}

	if (ctx->vddi_enable)
		gpiod_set_value_cansleep(ctx->vddi_enable, 1);
	if (of_machine_is_compatible("xiaomi,miel"))
		usleep_range(2000, 3000);
	if (ctx->vci_enable)
		gpiod_set_value_cansleep(ctx->vci_enable, 1);
	usleep_range(5000, 10000);

	if (ctx->reset_gpio) {
		gpiod_set_value_cansleep(ctx->reset_gpio, 0);
		if (of_machine_is_compatible("xiaomi,miel"))
			msleep(10);
		else
			usleep_range(2000, 3000);
		gpiod_set_value_cansleep(ctx->reset_gpio, 1);
		if (of_machine_is_compatible("xiaomi,miel"))
			msleep(20);
		else
			usleep_range(12000, 15000);
	}

	/* Панель получает команды до старта видеопотока, когда DSI уже включён. */
	ctx->prepared = true;
	ret = fleur_panel_init(ctx);
	if (ret < 0) {
		fleur_panel_unprepare(panel);
		return dev_err_probe(ctx->dev, ret, "Failed to initialize panel\n");
	}
	/* Считываем уровни GPIO после включения для проверки цепочки питания. */
	dev_info(ctx->dev, "Panel GPIO raw reset=%d vddi=%d vci=%d\n",
		 ctx->reset_gpio ? gpiod_get_raw_value_cansleep(ctx->reset_gpio) : -1,
		 ctx->vddi_enable ? gpiod_get_raw_value_cansleep(ctx->vddi_enable) : -1,
		 ctx->vci_enable ? gpiod_get_raw_value_cansleep(ctx->vci_enable) : -1);
	/* Ответ панели помогает отличить ошибку питания от отсутствия видеопотока. */
	ret = mipi_dsi_set_maximum_return_packet_size(dsi, 1);
	if (ret >= 0)
		ret = mipi_dsi_dcs_get_power_mode(dsi, &power_mode);
	if (ret < 0)
		dev_warn(ctx->dev, "DCS power mode read failed: %d\n", ret);
	else
		dev_info(ctx->dev, "DCS power mode: 0x%02x\n", power_mode);
	return 0;
}

static int fleur_panel_unprepare(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);

	if (!ctx->prepared)
		return 0;

	if (ctx->reset_gpio)
		gpiod_set_value_cansleep(ctx->reset_gpio, 0);
	usleep_range(5000, 10000);

	if (ctx->vci_enable)
		gpiod_set_value_cansleep(ctx->vci_enable, 0);
	if (ctx->vddi_enable)
		gpiod_set_value_cansleep(ctx->vddi_enable, 0);

	ctx->prepared = false;
	return 0;
}

/* Последовательность панели 0b из штатного драйвера Xiaomi MT6781. */
static void fleur_panel_init_0b(struct mipi_dsi_multi_context *dsi_ctx)
{
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x11);
	msleep(100);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x35, 0x00);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB2, 0x01, 0x31);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB0, 0x00, 0x11, 0xFE);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFE, 0x00);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x9D, 0x01);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x9E, 0x11, 0x00, 0x00, 0x89, 0x30, 0x80, 0x09,
		0x60, 0x04, 0x38, 0x00, 0x28, 0x02, 0x1C, 0x02,
		0x1C, 0x02, 0x00, 0x02, 0x0E, 0x00, 0x20, 0x03,
		0xDD, 0x00, 0x07, 0x00, 0x0C, 0x02, 0x77, 0x02,
		0x8B, 0x18, 0x00, 0x10, 0xF0, 0x03, 0x0C, 0x20,
		0x00, 0x06, 0x0B, 0x0B, 0x33, 0x0E, 0x1C, 0x2A,
		0x38, 0x46, 0x54, 0x62, 0x69, 0x70, 0x77, 0x79,
		0x7B, 0x7D, 0x7E, 0x01, 0x02, 0x01, 0x00, 0x09,
		0x40, 0x09, 0xBE, 0x19, 0xFC, 0x19, 0xFA, 0x19,
		0xF8, 0x1A, 0x38, 0x1A, 0x78, 0x1A, 0xB6, 0x2A,
		0xF6, 0x2B, 0x34, 0x2B, 0x74, 0x3B, 0x74, 0x6B,
		0xF4, 0x00);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x60, 0x21);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF7, 0x0B);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xE1, 0x8B);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xED, 0x00, 0x01);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB0, 0x00, 0x06, 0xF4);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF4, 0x1F);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB0, 0x00, 0x0D, 0xB2);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB2, 0x10);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB0, 0x00, 0x0C, 0xB2);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xB2, 0x20);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x53, 0x28);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF7, 0x0B);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xCD, 0x29, 0x00, 0x08);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	msleep(40);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFE, 0xB0);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFE, 0x30);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF7, 0x0B);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xFC, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0xF0, 0xA5, 0xA5);
	msleep(120);
	mipi_dsi_dcs_write_seq_multi(dsi_ctx, 0x29);
}

static int fleur_panel_init(struct fleur_panel *ctx)
{
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = dsi };

	if (of_device_get_match_data(ctx->dev)) {
		fleur_panel_init_0b(&dsi_ctx);
		if (dsi_ctx.accum_err)
			return dsi_ctx.accum_err;
		return 0;
	}

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x11);
	msleep(20);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x2C, 0xE0, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xE0, 0x00, 0x03, 0x95, 0x07, 0x85, 0x03, 0x39, 0x05, 0x6D, 0x05, 0x51);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x41, 0xE0, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xE0, 0x03);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB2, 0x01, 0x30);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x08, 0xEA, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xEA, 0xF6, 0x89);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x0A, 0xEA, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xEA, 0x55, 0x01, 0x04);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x0D, 0xEA, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xEA, 0xFF, 0xFF);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x74, 0xE1, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xE1, 0x3F);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x10, 0xEA, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xEA, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x0B, 0xCE, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xCE, 0x11, 0xFC, 0xFC);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x60, 0x21);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF7, 0x07);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x32, 0xF6, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF6, 0x24, 0x00, 0x19, 0x00, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x09, 0xCD);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xCD, 0x08, 0x48, 0x20);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x9D, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x9E, 0x11, 0x00, 0x00, 0x89, 0x30, 0x80, 0x09, 0x60,
	                                    0x04, 0x38, 0x00, 0x28, 0x02, 0x1C, 0x02, 0x1C,
	                                    0x02, 0x00, 0x02, 0x0E, 0x00, 0x20, 0x03, 0xDD,
	                                    0x00, 0x07, 0x00, 0x0C, 0x02, 0x77, 0x02, 0x8B,
	                                    0x18, 0x00, 0x10, 0xF0, 0x03, 0x0C, 0x20, 0x00,
	                                    0x06, 0x0B, 0x0B, 0x33, 0x0E, 0x1C, 0x2A, 0x38,
	                                    0x46, 0x54, 0x62, 0x69, 0x70, 0x77, 0x79, 0x7B,
	                                    0x7D, 0x7E, 0x01, 0x02, 0x01, 0x00, 0x09, 0x40,
	                                    0x09, 0xBE, 0x19, 0xFC, 0x19, 0xFA, 0x19, 0xF8,
	                                    0x1A, 0x38, 0x1A, 0x78, 0x1A, 0xB6, 0x2A, 0xF6,
	                                    0x2B, 0x34, 0x2B, 0x74, 0x3B, 0x74, 0x6B, 0xF4,
	                                    0x00);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0x5A, 0x5A);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x0D, 0xB2, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB2, 0x20);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB0, 0x00, 0x0C, 0xB2, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xB2, 0x30);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF1, 0xA5, 0xA5);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x53, 0x30);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xF7, 0x07);
	msleep(140);

	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x29);
	if (dsi_ctx.accum_err)
		return dsi_ctx.accum_err;

	return 0;
}

static int fleur_panel_enable(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);

	ctx->enabled = true;
	return 0;
}

static int fleur_panel_disable(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	int ret;

	if (!ctx->enabled)
		return 0;

	ret = mipi_dsi_dcs_set_display_off(dsi);
	if (ret < 0)
		return ret;
	msleep(20);

	ret = mipi_dsi_dcs_enter_sleep_mode(dsi);
	if (ret < 0)
		return ret;
	msleep(80);

	ctx->enabled = false;
	return 0;
}

static const struct drm_display_mode default_mode = {
	.clock = 322629,
	.hdisplay = 1080,
	.hsync_start = 1080 + 184,
	.hsync_end = 1080 + 184 + 80,
	.htotal = 1080 + 184 + 80 + 130,
	.vdisplay = 2400,
	.vsync_start = 2400 + 1236,
	.vsync_end = 2400 + 1236 + 2,
	.vtotal = 2400 + 1236 + 2 + 10,
};

static int fleur_panel_get_modes(struct drm_panel *panel,
                               struct drm_connector *connector)
{
	struct drm_display_mode *mode;

	mode = drm_mode_duplicate(connector->dev, &default_mode);
	if (!mode)
		return -ENOMEM;

	drm_mode_set_name(mode);
	mode->type = DRM_MODE_TYPE_PREFERRED | DRM_MODE_TYPE_DRIVER;
	drm_mode_probed_add(connector, mode);

	connector->display_info.width_mm = 70;
	connector->display_info.height_mm = 155;

	return 1;
}

static const struct drm_panel_funcs fleur_panel_funcs = {
	.prepare = fleur_panel_prepare,
	.unprepare = fleur_panel_unprepare,
	.enable = fleur_panel_enable,
	.disable = fleur_panel_disable,
	.get_modes = fleur_panel_get_modes,
};

static int fleur_backlight_update(struct backlight_device *bl)
{
	struct fleur_panel *ctx = bl_get_data(bl);
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	unsigned int level = backlight_get_brightness(bl);
	u8 cmd[] = { 0x51, level >> 8, level & 0xff };
	ssize_t ret;

	if (!ctx->enabled)
		return 0;

	ret = mipi_dsi_dcs_write_buffer(dsi, cmd, sizeof(cmd));
	return ret < 0 ? ret : 0;
}

static const struct backlight_ops fleur_backlight_ops = {
	.update_status = fleur_backlight_update,
};

static int fleur_panel_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct fleur_panel *ctx;
	struct backlight_properties props = { 0 };
	int ret;

	/* Загрузчик оставляет оба варианта панели, но соединяет только один. */
	if (dev->of_node) {
		struct device_node *ep, *remote, *back;
		bool connected;

		ep = of_graph_get_next_endpoint(dev->of_node, NULL);
		if (ep) {
			remote = of_graph_get_remote_endpoint(ep);
			back = remote ? of_graph_get_remote_endpoint(remote) : NULL;
			connected = back == ep;
			of_node_put(back);
			of_node_put(remote);
			of_node_put(ep);
			if (!connected)
				return -ENODEV;
		}
	}

	ctx = devm_kzalloc(dev, sizeof(*ctx), GFP_KERNEL);
	if (!ctx)
		return -ENOMEM;

	ctx->dev = dev;

	ctx->reset_gpio = devm_gpiod_get_optional(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->reset_gpio))
		return dev_err_probe(dev, PTR_ERR(ctx->reset_gpio), "Failed to get reset GPIO\n");

	ctx->vddi_enable = devm_gpiod_get_optional(dev, "vddi", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->vddi_enable))
		return dev_err_probe(dev, PTR_ERR(ctx->vddi_enable), "Failed to get VDDI GPIO\n");

	ctx->vci_enable = devm_gpiod_get_optional(dev, "vci", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->vci_enable))
		return dev_err_probe(dev, PTR_ERR(ctx->vci_enable), "Failed to get VCI GPIO\n");

	mipi_dsi_set_drvdata(dsi, ctx);

	dsi->lanes = 4;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST |
			  MIPI_DSI_MODE_LPM | MIPI_DSI_CLOCK_NON_CONTINUOUS;

	drm_panel_init(&ctx->panel, dev, &fleur_panel_funcs, DRM_MODE_CONNECTOR_DSI);
	/* Для команд подготовки нужны питание и тактирование DSI. */
	ctx->panel.prepare_prev_first = true;

	if (of_find_property(dev->of_node, "backlight", NULL)) {
		ret = drm_panel_of_backlight(&ctx->panel);
		if (ret)
			return dev_err_probe(dev, ret, "Failed to get backlight\n");
	} else {
		props.type = BACKLIGHT_RAW;
		props.max_brightness = 2047;
		props.brightness = 512;
		ctx->panel.backlight = devm_backlight_device_register(dev,
			dev_name(dev), dev, ctx, &fleur_backlight_ops, &props);
		if (IS_ERR(ctx->panel.backlight))
			return PTR_ERR(ctx->panel.backlight);
	}

	drm_panel_add(&ctx->panel);

	ret = mipi_dsi_attach(dsi);
	if (ret < 0) {
		drm_panel_remove(&ctx->panel);
		return ret;
	}

	return 0;
}

static void fleur_panel_remove(struct mipi_dsi_device *dsi)
{
	struct fleur_panel *ctx = mipi_dsi_get_drvdata(dsi);

	mipi_dsi_detach(dsi);
	drm_panel_remove(&ctx->panel);
}

static const struct of_device_id fleur_panel_of_match[] = {
	{ .compatible = "xiaomi,fleur-amoled-panel" },
	{ .compatible = "dsi_panel_k7s_38_0c_0a_video" },
	{ .compatible = "dsi_panel_k7s_38_0c_0b_video", .data = (void *)1 },
	{ /* sentinel */ }
};
MODULE_DEVICE_TABLE(of, fleur_panel_of_match);

static struct mipi_dsi_driver fleur_panel_driver = {
	.driver = {
		.name = "panel-xiaomi-fleur",
		.of_match_table = fleur_panel_of_match,
	},
	.probe = fleur_panel_probe,
	.remove = fleur_panel_remove,
};
module_mipi_dsi_driver(fleur_panel_driver);

MODULE_AUTHOR("Thomas");
MODULE_DESCRIPTION("DRM Panel Driver for Xiaomi Redmi Note 11S AMOLED Panel");
MODULE_LICENSE("GPL");
