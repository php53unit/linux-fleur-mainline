/* SPDX-License-Identifier: GPL-2.0-only */
#include "settings.h"

static struct board *board_live;
static struct i2c_adapter *bus_live;
static struct platform_device *capture_dev;

static int exercise(struct platform_device *pdev);

static int write_sensor(u16 reg, u16 value)
{
	u8 buf[4] = { reg >> 8, reg, INPUT == REAR ? value >> 8 : value, value };
	struct i2c_msg msg = { .addr = 0x10, .buf = buf, .len = INPUT == REAR ? 4 : 3 };
	int ret;

	if (!display_on(board_live))
		return -EHOSTDOWN;
	ret = i2c_transfer(bus_live, &msg, 1);
	return ret == 1 ? 0 : ret < 0 ? ret : -EIO;
}

#include "focus.h"

static int source(struct receiver *r, bool on)
{
	int ret;

	if (on && (r->input != INPUT || !r->armed || ready(board_live)))
		return -EHOSTDOWN;
	ret = write_sensor(0x0100, on ? (INPUT == FRONT ? 1 : 0x0100) : 0);
	pr_info("stream=%u ret=%d\n", on, ret);
	if (!on)
		msleep(45);
	return ret;
}

static int grab(struct board *b, struct i2c_adapter *bus)
{
	unsigned int i;
	int ret = ready(b);

	if (ret || !capture_dev)
		return ret ?: -ENODEV;
	bus_live = bus;
	board_live = b;
	for (i = 0; i < ARRAY_SIZE(init_regs); ++i) {
		u16 addr = init_regs[i][0], v = init_regs[i][1];

		if (addr == 0xffff && v <= 5) {
			usleep_range(v * 1000, v * 1000 + 400);
			continue;
		}
		if (addr == 0x100 || addr == 0xffff)
			return -EINVAL;
		ret = write_sensor(addr, v);
		if (ret) {
			pr_err("setup at %u reg=%04x ret=%d\n", i, addr, ret);
			return ret;
		}
	}
	pr_info("%s preview registers=%u\n", modes[INPUT].name, i);
	ret = ready(b);
	if (!ret)
		init_lens();
#ifdef MIEL_REAR
	if (!meta.near_dac)
		park_lens();
#endif
	if (!ret)
		ret = exercise(capture_dev);
	park_lens();
	bus_live = NULL;
	board_live = NULL;
	return ret;
}
