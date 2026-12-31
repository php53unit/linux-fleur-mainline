/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_CAM_POWER_H
#define MIEL_CAM_POWER_H
#include <linux/bits.h>
#include <linux/types.h>

/* RST_B, ON, ON_2ND установлены. ISO, CLK_DIS, SRAM_PDN и его ACK сняты. */
static inline bool miel_power_ready(u32 value)
{
	return (value & (GENMASK(4, 0) | BIT(8) | BIT(12))) ==
		(BIT(0) | BIT(2) | BIT(3));
}
#endif
