// SPDX-License-Identifier: GPL-2.0-only
#include <stdbool.h>
#include <assert.h>
#include "fleur-swtp-debounce.h"

int main(void)
{
	assert(fleur_swtp_may_transmit(0, 0, true));
	assert(!fleur_swtp_may_transmit(1, 1, true));
	assert(!fleur_swtp_may_transmit(0, 1, true));
	assert(!fleur_swtp_may_transmit(1, 0, true));
	assert(!fleur_swtp_may_transmit(-1, 0, true));
	assert(!fleur_swtp_may_transmit(0, 0, false));
	return 0;
}
