// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../../../sound/soc/mediatek/mt6781/miel-fsm.h"

int main(int argc, char **argv)
{
	unsigned char b[1138];
	struct miel_fsm_view v;
	FILE *f;
	assert(argc == 2);
	f = fopen(argv[1], "rb");
	assert(f && fread(b, 1, sizeof(b), f) == sizeof(b) && fgetc(f) == EOF);
	fclose(f);
	assert(!miel_fsm_parse(b, sizeof(b), 0x34, &v) && v.tcoef == 229);
	assert(!miel_fsm_parse(b, sizeof(b), 0x35, &v) && v.tcoef == 229);
	assert(miel_fsm_parse(b, sizeof(b), 0x36, &v));
	assert(miel_fsm_parse(b, sizeof(b) - 1, 0x34, &v));
	b[100] ^= 1;
	assert(miel_fsm_parse(b, sizeof(b), 0x34, &v));
	puts("MIEL_FSM_OK");
	return 0;
}
