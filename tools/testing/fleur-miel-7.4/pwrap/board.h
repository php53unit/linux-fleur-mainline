/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_BOARD_H
#define MIEL_BOARD_H
#include <linux/of.h>
#include "../ufs-a.h"

static inline bool disabled(const char *path)
{
	struct device_node *np = of_find_node_by_path(path);
	bool ok = np && of_property_match_string(np, "status", "disabled") == 0;

	of_node_put(np);
	return ok;
}

static inline bool is_miel(void)
{
	return of_machine_is_compatible("xiaomi,miel") &&
	       of_machine_is_compatible("mediatek,mt6781") &&
	       disabled("/msdc0@11230000") && miel_ufs_a() &&
	       disabled("/msdc1@11240000") && disabled("/pwrap@1000d000");
}

#endif
