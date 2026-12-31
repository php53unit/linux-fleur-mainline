/* SPDX-License-Identifier: GPL-2.0-only */
#include "model250_gate.h"

struct sim250 {
	struct cs_io io;
	u32 facts;
};

static int proof250(struct cs_io *io, struct cs_proof *p)
{
	p->facts = container_of(io, struct sim250, io)->facts;
	p->generation = io->generation;
	p->clock = io->profile;
	return 0;
}

static int run250(void)
{
	struct sim250 s = { .io = { .generation = 1, .profile = CS_SHARED, .proof = proof250 } };
	int i, accepted = 0, mask = -1;

	for (i = 0; i < ARRAY_SIZE(resources250); i++)
		printk(KERN_INFO "V250_BASE %d %d %d\n", i, resources250[i][3],
		       baseline32(resources250[i]));
	/* Факты задаём отдельно. Пассивный снимок не выдаёт полномочий. */
	for (i = 0; i < BIT(CS_FACTS); i++) {
		s.facts = i;
		if (!cs_permit(&s.io)) {
			accepted++;
			mask = i;
		}
	}
	printk(KERN_INFO "V250_FACTS %d %x %d\n", accepted, mask, cs_permit(&s.io));
	return 0;
}
