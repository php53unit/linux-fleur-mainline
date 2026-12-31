/* SPDX-License-Identifier: GPL-2.0-only */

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
#include "setup.h"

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
	int ret = ready(b);

	if (ret || !capture_dev)
		return ret ?: -ENODEV;
	bus_live = bus;
	board_live = b;
	ret = setup_semco();
	if (ret)
		goto clear;
	init_lens();
	ret = exercise(capture_dev);
	park_lens();
clear:
	bus_live = NULL;
	board_live = NULL;
	return ret;
}
