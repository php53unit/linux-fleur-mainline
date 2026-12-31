/* SPDX-License-Identifier: GPL-2.0-only */
#include "model244_gate.h"

static int run244(void)
{
	struct miel_owner o = {};
	struct miel_facts *f = &o.live;
	int rc[10], i;

	rc[0] = owner_check244(&o);
	f->clock_valid = true;
	rc[1] = owner_check244(&o);
	f->epoch = 1;
	f->clock_valid = false;
	rc[2] = owner_check244(&o);
	f->clock_valid = true;
	rc[3] = owner_check244(&o);
	f->power_epoch = f->clock_epoch = 1;
	rc[4] = owner_check244(&o);
	f->powered = f->deisolated = f->bus_open = true;
	f->running = f->axi_running = f->self_running = true;
	rc[5] = owner_check244(&o);
	f->permitted = f->exclusive = true;
	rc[6] = owner_check244(&o);
	/* Положительный контроль касается только проверки владельца. */
	f->drained = true;
	rc[7] = owner_check244(&o);
	f->cfg5 = BIT(16);
	rc[8] = owner_check244(&o);
	f->cfg5 = U32_MAX;
	rc[9] = owner_check244(&o);
	for (i = 0; i < ARRAY_SIZE(rc); i++)
		printk(KERN_INFO "V244_OWNER %d %d\n", i, rc[i]);
	return 0;
}
