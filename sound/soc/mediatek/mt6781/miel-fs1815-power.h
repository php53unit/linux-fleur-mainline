/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_FS1815_POWER_H
#define MIEL_FS1815_POWER_H

static int miel_amp_off(struct miel_amp *a)
{
	int ret = miel_amp_standby(a);
	int reset = gpiod_set_value_cansleep(a->reset, 0);

	a->on = false;
	return reset ? reset : ret;
}

static int miel_amp_on(struct miel_amp *a)
{
	int ret;

	if (a->on)
		return 0;
	/* Даже при нуле на этой линии I²C принимает все настройки K7S. */
	ret = gpiod_set_value_cansleep(a->reset, 0);
	if (ret)
		return ret;
	msleep(10);
	ret = gpiod_set_value_cansleep(a->reset, 1);
	if (!ret) {
		usleep_range(1000, 1500);
		ret = miel_amp_configure(a);
	}
	if (ret) {
		int stop = miel_amp_off(a);

		return stop ? stop : ret;
	}
	a->on = true;
	return 0;
}
#endif
