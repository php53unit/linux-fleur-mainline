// SPDX-License-Identifier: GPL-2.0-only
#include <linux/of.h>
#include <linux/unaligned.h>
#include <mt-plat/mtk_boot_common.h>

/* LK передаёт atag,boot в порядке байтов ARM64. При отсутствии тега
 * режим неизвестен, поэтому обычная загрузка не предполагается.
 */
enum boot_mode_t get_boot_mode(void)
{
	const struct property *prop;
	struct device_node *chosen;
	u32 mode = UNKNOWN_BOOT;

	chosen = of_find_node_by_path("/chosen");
	if (!chosen)
		return UNKNOWN_BOOT;
	prop = of_find_property(chosen, "atag,boot", NULL);
	if (prop && prop->value && prop->length >= 4 * sizeof(u32)) {
		u32 value = get_unaligned_le32((u8 *)prop->value + 2 * sizeof(u32));

		if (value <= UNKNOWN_BOOT)
			mode = value;
	}
	of_node_put(chosen);
	return mode;
}

bool is_meta_mode(void)
{
	return get_boot_mode() == META_BOOT;
}

bool is_advanced_meta_mode(void)
{
	return get_boot_mode() == ADVMETA_BOOT;
}
