/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_SWTP_DEBOUNCE_H
#define FLEUR_SWTP_DEBOUNCE_H

#include <linux/types.h>

/* При ошибке чтения, смене уровня или потере готовности передача запрещена. */
static inline bool fleur_swtp_may_transmit(int level, int expected, bool ready)
{
	return ready && level == 0 && expected == 0;
}

#endif
