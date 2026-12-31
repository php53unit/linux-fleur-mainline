// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>

struct gpio_desc {
	int level, calls, fail;
};
struct miel_amp {
	struct gpio_desc *reset;
	bool on;
	int init, stop, configs, stops;
};
static unsigned int delay;

static int gpiod_set_value_cansleep(struct gpio_desc *d, int high)
{
	if (high)
		assert(!d->level && delay == 10);
	delay = 0;
	d->level = high;
	return ++d->calls == d->fail ? -EIO : 0;
}

static void msleep(int ms)
{
	delay = ms;
}

static void usleep_range(int low, int high)
{
	assert(low >= 1000 && high > low);
	delay = low;
}

static int miel_amp_configure(struct miel_amp *a)
{
	assert(delay == 1000 && a->reset->level);
	a->configs++;
	return a->init;
}

static int miel_amp_standby(struct miel_amp *a)
{
	a->stops++;
	return a->stop;
}

#include "../../../sound/soc/mediatek/mt6781/miel-fs1815-power.h"

int main(void)
{
	struct gpio_desc lines[2] = { 0 };
	struct miel_amp a = { .reset = &lines[0] }, b = { .reset = &lines[1] };

	assert(!miel_amp_on(&a) && !miel_amp_on(&b));
	assert(!miel_amp_on(&a) && a.configs == 1);
	assert(!miel_amp_off(&b) && !lines[1].level && lines[0].level);
	assert(!miel_amp_off(&a) && !lines[0].level);
	b.init = -ETIMEDOUT;
	assert(miel_amp_on(&b) == -ETIMEDOUT && !b.on && !lines[1].level);
	lines[0].fail = lines[0].calls + 2;
	assert(miel_amp_on(&a) == -EIO && !a.on && !lines[0].level);
	assert(a.configs == 1 && a.stops == 2);
	assert(!miel_amp_on(&a));
	a.stop = -EIO;
	assert(miel_amp_off(&a) == -EIO && !lines[0].level && !a.on);
	puts("MIEL_AMP_RESET_OK");
	return 0;
}
