// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "miel-audio-policy.h"

struct fake {
	unsigned int value, reads, writes, fail_read;
	int fail_write, stuck;
};

static int read_fake(void *context, unsigned int *value)
{
	struct fake *f = context;

	if (++f->reads == f->fail_read)
		return -ETIMEDOUT;
	*value = f->value;
	return 0;
}

static int write_fake(void *context, unsigned int value)
{
	struct fake *f = context;

	f->writes++;
	if (f->fail_write)
		return -ETIMEDOUT;
	if (!f->stuck)
		f->value = value;
	return 0;
}

int main(void)
{
	const struct miel_audio_rail_io io = { read_fake, write_fake };
	struct fake f = { .value = 0x53a0 };

	assert(!miel_audio_rail_update(&io, &f, 1) && f.value == 0x53a1);
	f.value |= 0x0400; /* Другой владелец изменил соседние биты. */
	assert(!miel_audio_rail_update(&io, &f, 0) && f.value == 0x57a0);
	f = (struct fake){ .value = 0x4321 };
	assert(!miel_audio_rail_update(&io, &f, 1) && !f.writes);
	f = (struct fake){ .fail_read = 1 };
	assert(miel_audio_rail_update(&io, &f, 1) == -ETIMEDOUT && !f.writes);
	f = (struct fake){ .fail_write = 1 };
	assert(miel_audio_rail_update(&io, &f, 1) == -ETIMEDOUT);
	f = (struct fake){ .fail_read = 2 };
	assert(miel_audio_rail_update(&io, &f, 1) == -ETIMEDOUT && f.value == 1);
	assert(!miel_audio_rail_update(&io, &f, 0) && f.value == 0);
	f = (struct fake){ .stuck = 1 };
	assert(miel_audio_rail_update(&io, &f, 1) == -EIO);
	return 0;
}
