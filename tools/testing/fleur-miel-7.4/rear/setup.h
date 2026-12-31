/* SPDX-License-Identifier: GPL-2.0-only */
#include "rear-bus.h"

static bool sensor_check;
module_param(sensor_check, bool, 0400);
MODULE_PARM_DESC(sensor_check, "Только сверка сенсора, без питания привода и кадров");

static int setup_ok(void)
{
	return display_on(board_live) ? 0 : -EHOSTDOWN;
}

static int setup_semco(void)
{
	static const u16 expected[][2] = {
		{ 0x034c, 4000 }, { 0x034e, 3000 }, { 0x0340, 0x12c2 },
		{ 0x0202, 3800 }, { 0x0204, 64 },
	};
	ktime_t start = ktime_get();
	int ret = miel_semco_setup(bus_live, setup_ok);
	unsigned int i;

	for (i = 0; !ret && i < ARRAY_SIZE(expected); ++i) {
		u8 data[2];

		ret = read_reg(board_live, bus_live, 0x10, expected[i][0], data, 2);
		if (!ret && ((data[0] << 8) | data[1]) != expected[i][1]) {
			pr_err("sensor reg=%04x got=%02x%02x expected=%04x\n",
			       expected[i][0], data[0], data[1], expected[i][1]);
			ret = -EIO;
		}
	}
	if (!ret)
		ret = ready(board_live);
	pr_info("Semco setup_us=%lld checked=%u dry=%u rc=%d\n",
		ktime_us_delta(ktime_get(), start), i, sensor_check, ret);
	return ret ?: (sensor_check ? -ENODATA : 0);
}
