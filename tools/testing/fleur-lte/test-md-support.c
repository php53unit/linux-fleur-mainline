// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "fleur-md-support.h"

int main(void)
{
	assert(fleur_ubin_support(1, 12, 8, 26) == 12);
	assert(fleur_ubin_support(1, 0, 8, 26) == 1);
	assert(fleur_ubin_support(1, 7, 8, 26) == 1);
	assert(fleur_ubin_support(1, 27, 8, 26) == 1);
	assert(fleur_ubin_support(9, 12, 8, 26) == 9);
	assert(fleur_ubin_support(0x5a000003, 12, 8, 26) == 0x5a000003);
	assert(fleur_ubin_support(-1, 12, 8, 26) == -1);
	return 0;
}
