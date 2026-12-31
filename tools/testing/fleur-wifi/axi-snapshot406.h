// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_AXI_SNAPSHOT406_H
#define MIEL_AXI_SNAPSHOT406_H

#include <linux/errno.h>
#include <linux/types.h>

struct axi_snapshot406 {
	u32 gals, busy;
	bool valid;
};

struct axi_capture406 {
	struct axi_snapshot406 before, after;
};

typedef int (*axi_read_word406)(void *ctx, u32 offset, u32 *word);

static inline void axi_snapshot406_read(struct axi_snapshot406 *out,
					axi_read_word406 read_word, void *ctx)
{
	u32 gals, busy;

	*out = (struct axi_snapshot406){};
	if (!read_word || read_word(ctx, 0xbc018, &gals) ||
	    read_word(ctx, 0xbc020, &busy) || gals == U32_MAX || busy == U32_MAX)
		return;
	*out = (struct axi_snapshot406){ .gals = gals, .busy = busy, .valid = true };
}

static inline void axi_snapshot406_format(char *buf, size_t len,
					  const struct axi_capture406 *capture)
{
	char before[18] = "unknown", after[18] = "unknown";

	if (capture->before.valid)
		scnprintf(before, sizeof(before), "%08x:%08x",
			  capture->before.gals, capture->before.busy);
	if (capture->after.valid)
		scnprintf(after, sizeof(after), "%08x:%08x",
			  capture->after.gals, capture->after.busy);
	scnprintf(buf, len, "axidbg=%s/%s", before, after);
}

#endif
