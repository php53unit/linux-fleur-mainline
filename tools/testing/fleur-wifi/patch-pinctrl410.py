#!/usr/bin/env python3
"""Подключить Wi-Fi v410 к общему замку pinctrl MT6781."""
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")


def replace(old, new):
    global text
    if text.count(old) != 1:
        raise ValueError(old)
    text = text.replace(old, new)


replace(
    "static int board_rd_reg(void *ctx, enum conn405_area area, u16 off, u32 *value)",
    """extern int mt6781_fleur_wifi_reg(unsigned int reg, u32 *value, bool write);

static bool fleur_pinctrl_ready(void)
{
	u32 value;

	return !mt6781_fleur_wifi_reg(0x470, &value, false);
}

static int board_rd_reg(void *ctx, enum conn405_area area, u16 off, u32 *value)""",
)
replace(
    """	if (!value)
		return -EINVAL;
	base = board_area(b, area);""",
    """	if (!value)
		return -EINVAL;
	if (area == CONN405_GPIO || area == CONN405_IOCFG) {
		if ((area == CONN405_GPIO && (off == 0x470 || off == 0x480)) ||
		    (area == CONN405_IOCFG && off == 0xc00))
			return mt6781_fleur_wifi_reg(off, value, false);
		return -EINVAL;
	}
	base = board_area(b, area);""",
)
replace(
    """static int board_wr_reg(void *ctx, enum conn405_area area, u16 off, u32 value)
{
	struct board_ctx *b = ctx;
	void __iomem *base;

	base = board_area(b, area);""",
    """static int board_wr_reg(void *ctx, enum conn405_area area, u16 off, u32 value)
{
	struct board_ctx *b = ctx;
	void __iomem *base;

	if (area == CONN405_GPIO || area == CONN405_IOCFG) {
		if ((area == CONN405_GPIO && (off == 0x470 || off == 0x480)) ||
		    (area == CONN405_IOCFG && off == 0xc00))
			return mt6781_fleur_wifi_reg(off, &value, true);
		return -EINVAL;
	}
	base = board_area(b, area);""",
)
replace('!disabled("/pinctrl") || !miel_spm_safe()', '!fleur_pinctrl_ready() || !miel_spm_safe()')
replace(
    """	b->gpio = claim_map(0x10005000, SZ_4K, "miel-conn405-gpio",
			    &b->gpio_region);
	b->iocfg = claim_map(0x10002000, SZ_4K, "miel-conn405-iocfg",
			     &b->iocfg_region);
""",
    "",
)
replace('!b->gpio || !b->iocfg || !b->rf)', '!fleur_pinctrl_ready() || !b->rf)')
# Запись всего слова IOCFG вызывает цветной шум на AMOLED. На miel
# сохраняем настройки, оставленные загрузчиком и pinctrl.
replace(
    "io_changed = r->io_pre != CONN405_IO_VAL;",
    "io_changed = false;",
)
path.write_text(text, encoding="utf-8")
