// SPDX-License-Identifier: (GPL-2.0 OR MIT)
/*
 * Copyright (c) 2026 Thomas <git@dinolek.me>
 */

#include <linux/delay.h>
#include <linux/device.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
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

static int fleur_panel_prepare(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);

	if (ctx->prepared)
		return 0;

	if (ctx->vddi_enable)
		gpiod_set_value_cansleep(ctx->vddi_enable, 1);
	if (ctx->vci_enable)
		gpiod_set_value_cansleep(ctx->vci_enable, 1);
	usleep_range(5000, 10000);

	if (ctx->reset_gpio) {
		gpiod_set_value_cansleep(ctx->reset_gpio, 0);
		usleep_range(2000, 3000);
		gpiod_set_value_cansleep(ctx->reset_gpio, 1);
		usleep_range(12000, 15000);
	}

	ctx->prepared = true;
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

static int fleur_panel_enable(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = dsi };

	if (ctx->enabled)
		return 0;

	mipi_dsi_dcs_exit_sleep_mode_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 20);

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
	mipi_dsi_msleep(&dsi_ctx, 140);

	mipi_dsi_dcs_set_display_on_multi(&dsi_ctx);

	if (dsi_ctx.accum_err)
		return dsi_ctx.accum_err;

	ctx->enabled = true;
	return 0;
}

static int fleur_panel_disable(struct drm_panel *panel)
{
	struct fleur_panel *ctx = to_fleur_panel(panel);
	struct mipi_dsi_device *dsi = to_mipi_dsi_device(ctx->dev);
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = dsi };

	if (!ctx->enabled)
		return 0;

	mipi_dsi_dcs_set_display_off_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 20);

	mipi_dsi_dcs_enter_sleep_mode_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 80);

	if (dsi_ctx.accum_err)
		return dsi_ctx.accum_err;

	ctx->enabled = false;
	return 0;
}

static const struct drm_display_mode default_mode = {
	.clock = 322629,
	.hdisplay = 1080,
	.hsync_start = 1080 + 20,
	.hsync_end = 1080 + 20 + 2,
	.htotal = 1080 + 20 + 2 + 10,
	.vdisplay = 2400,
	.vsync_start = 2400 + 20,
	.vsync_end = 2400 + 20 + 2,
	.vtotal = 2400 + 20 + 2 + 10,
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

static int fleur_panel_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct fleur_panel *ctx;
	int ret;

	ctx = devm_kzalloc(dev, sizeof(*ctx), GFP_KERNEL);
	if (!ctx)
		return -ENOMEM;

	ctx->dev = dev;

	ctx->reset_gpio = devm_gpiod_get_optional(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->reset_gpio))
		return PTR_ERR(ctx->reset_gpio);

	ctx->vddi_enable = devm_gpiod_get_optional(dev, "vddi", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->vddi_enable))
		return PTR_ERR(ctx->vddi_enable);

	ctx->vci_enable = devm_gpiod_get_optional(dev, "vci", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->vci_enable))
		return PTR_ERR(ctx->vci_enable);

	mipi_dsi_set_drvdata(dsi, ctx);

	dsi->lanes = 4;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO | MIPI_DSI_MODE_VIDEO_BURST |
	                  MIPI_DSI_MODE_LPM;

	drm_panel_init(&ctx->panel, dev, &fleur_panel_funcs, DRM_MODE_CONNECTOR_DSI);

	ret = drm_panel_of_backlight(&ctx->panel);
	if (ret)
		return ret;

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
