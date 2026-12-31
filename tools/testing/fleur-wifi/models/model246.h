/* SPDX-License-Identifier: GPL-2.0-only */
struct replay246 {
	bool sent71, free71, ask71, edge71, idle71;
	u32 flags[3], reply[2], samples, reads;
};

static int sample246(struct replay246 *c, u32 *state)
{
	/* Преобразуем упакованные флаги snapshot67 в состояние state71. */
	u32 f = c->flags[c->samples++];

	if (f & 5)
		return -EBUSY;
	*state = !!(f & 2) + 2 * !!(f & 8);
	return 0;
}

#include "model246_gate.h"

static int run246(void)
{
	int i;

	for (i = 0; i < 21; i++) {
		struct replay246 c = { .flags = { 8, 8, 8 }, .reply = { 1, 1 } };
		int rc;

		if (i < 16)
			c.flags[0] = i;
		else if (i == 16)
			c.sent71 = true;
		else if (i == 17)
			c.reply[0] = 2;
		else if (i == 18)
			c.reply[1] = 0;
		else if (i == 19)
			c.flags[1] = 0;
		else
			c.flags[2] = 0;
		rc = entry246(&c);
		printk(KERN_INFO "V246_ENTRY %d %d %u %u\n", i, rc, c.samples, c.reads);
	}
	return 0;
}
