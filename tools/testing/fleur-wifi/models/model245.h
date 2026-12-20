/* SPDX-License-Identifier: GPL-2.0-only */
struct port58 {
	bool (*owns)(struct port58 *);
	bool (*drained)(struct port58 *);
	bool begin, box[3], set[2], clr, restored;
	atomic_t used;
	int mode, owners, drains, snapshots, states;
};

static bool owns245(struct port58 *p)
{
	p->owners++;
	return p->mode != 1 && !(p->mode == 3 && p->owners == 2);
}

static bool drain245(struct port58 *p)
{
	p->drains++;
	return p->mode != 2;
}

/* Считаем обращения вместо чтения MMIO. Отправки в стенде нет. */
static bool idle245(struct port58 *p)
{
	p->snapshots++;
	return p->mode != 4;
}

static int state58(struct port58 *p)
{
	p->states++;
	return p->mode == 5;
}

#include "model245_gate.h"

static int run245(void)
{
	int i;

	for (i = 0; i <= 6; i++) {
		struct port58 p = {
			.mode = i, .owns = i ? owns245 : NULL, .drained = drain245,
			.begin = true, .box = { true, true, true },
			.set = { true, true }, .clr = true,
		};
		int rc = gate245(&p, 1);
		int retry = gate245(&p, 1);

		printk(KERN_INFO "V245_PORT %d %d %d %d %d %d %d\n",
		       i, rc, retry, p.owners, p.drains, p.snapshots, p.states);
	}
	return 0;
}
