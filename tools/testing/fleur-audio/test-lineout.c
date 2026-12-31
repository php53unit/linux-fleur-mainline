// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "miel-audio-policy.h"

#define ARRAY_SIZE(x) (sizeof(x) / sizeof((x)[0]))
struct snd_soc_component;
struct regmap {
	unsigned short regs[0x2500];
	unsigned int op, fail, lost;
};

static void usleep_range(unsigned int lo, unsigned int hi)
{
	assert(hi > lo && (lo == 250 || lo == 100));
}

static int regmap_read(struct regmap *map, unsigned int reg, unsigned int *v)
{
	assert(miel_audio_readable(reg));
	*v = map->regs[reg];
	return ++map->op == map->fail ? -EIO : 0;
}

static int regmap_update_bits(struct regmap *map, unsigned int reg,
			      unsigned int mask, unsigned int v)
{
	unsigned int next = (map->regs[reg] & ~mask) | (v & mask);

	assert(miel_audio_readable(reg));
	assert(!(mask & miel_audio_protect_mask(reg)));
	assert(miel_audio_value(reg, map->regs[reg], next, &next));
	if (++map->op != map->lost)
		map->regs[reg] = next;
	return map->op == map->fail ? -EIO : 0;
}

static int regmap_write(struct regmap *map, unsigned int reg, unsigned int v)
{
	assert(reg == 0x223a && v == 1);
	return regmap_update_bits(map, reg, 1, 0);
}

#include "../../../sound/soc/codecs/mt6358-miel-lineout.h"

int main(void)
{
	struct miel_lo_state st = { 0 };
	struct regmap initial = { .regs = { [0x2240] = 1, [0x2420] = 0x155,
		[0x2422] = 0x20, [0x2424] = 0x2500, [0x241a] = 0x201 } };
	struct regmap m = initial;
	unsigned int ops, i;

	assert(!miel_lo_start(&m, &st));
	ops = m.op;
	assert(m.regs[0x2408] == 15 && m.regs[0x2416] == 0x107);
	assert(m.regs[0x2414] == 0x8b && m.regs[0x248a] == 0x912);
	assert(m.regs[0x248e] == 18);
	assert(m.regs[0x2422] == 0x21 && m.regs[0x2424] == 0x3555);
	assert(m.regs[0x2426] == 1 && !m.regs[0x2240]);
	assert(miel_lo_start(&m, &st) == -EBUSY);
	assert(!miel_lo_stop(&m, &st));
	assert(!memcmp(m.regs, initial.regs, sizeof(m.regs)));
	for (i = 1; i <= ops; ++i) {
		m = initial;
		m.fail = i;
		assert(miel_lo_start(&m, &st) == -EIO);
		assert(!st.count && !memcmp(m.regs, initial.regs, sizeof(m.regs)));
	}
	m = initial;
	m.lost = ops - 3;
	assert(miel_lo_start(&m, &st) == -EIO);
	assert(!memcmp(m.regs, initial.regs, sizeof(m.regs)));
	m = initial;
	m.regs[0x2408] = 9;
	assert(miel_lo_start(&m, &st) == -EBUSY && !st.count);
	m = initial;
	assert(!miel_lo_start(&m, &st));
	m.fail = m.op + 2;
	assert(miel_lo_stop(&m, &st) == -EIO && st.count);
	assert(!miel_lo_stop(&m, &st) && !st.count);
	assert(!memcmp(m.regs, initial.regs, sizeof(m.regs)));
	puts("MIEL_LINEOUT_OK");
	return 0;
}
