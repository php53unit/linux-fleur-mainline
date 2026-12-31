/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_STREAM_H
#define MIEL_STREAM_H
#include <linux/types.h>
struct controls {
	__u32 lines, gain, focus; /* усиление в 1/32, фокус 1..1001 или 0 (не менять) */
};
struct metadata {
	__u32 sequence, lines, gain, position, far_dac, near_dac;
};
#endif
