// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "miel-audio-policy.h"

int main(void)
{
	unsigned int out = 0;

	assert(!miel_audio_readable(0x1ac4));
	assert(!miel_audio_readable(0x00da));
	assert(!miel_audio_readable(0x2409));
	assert(miel_audio_value(0x07ac, 0x9240, 0x2000, &out) && out == 0xb240);
	assert(miel_audio_value(0x00d8, 0x8001, 0x0249, &out) && out == 0x8249);
	assert(!miel_audio_value(0x2408, 0, 0x1000, &out));
	assert(!miel_audio_value(0x2414, 0x10, 0, &out));
	assert(miel_audio_value(0x2408, 0x3000, 0x3001, &out) && out == 0x3001);
	assert(!miel_audio_value(0x1ac4, 0, 1, &out));
	assert(miel_audio_rail_value(0x53a0, 1) == 0x53a1);
	assert(miel_audio_rail_value(0x53a1, 0) == 0x53a0);
	return 0;
}
