// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/of.h>
#include <linux/mailbox_controller.h>

static int result, tx, rx;
static void done295(struct mbox_chan *ch, int rc)
{
	tx++;
	result = rc;
}

static void receive295(struct mbox_chan *ch, void *data)
{
	rx++;
}

#define MIEL_VCN_LAB
#define mbox_chan_txdone done295
#define mbox_chan_received_data receive295
#include "transport52.h"

static u64 lease295(struct mbox_chan *ch) { return 1; }
static bool fresh295(struct mbox_chan *ch, u64 epoch, unsigned int seq)
{
	return epoch == 1 && seq == 1;
}
static void kick295(void) {}

static int run295(int test)
{
	static struct wire52 w;
	static struct mbox_chan ch;
	static u32 out[18], in[22], set, clr;
	u32 words[] = { 0x201, 0x1c58, 1, 1, 0 };
	bool captured;
	int rc;

	tx = rx = result = set = clr = 0;
	w = (struct wire52){ .pm.lease = lease295, .fresh = fresh295,
		.out = out, .in = in, .set = &set, .clr = &clr, .kick = kick295 };
	ch.con_priv = &w.pm;
	rc = start52(&ch);
	if (rc)
		return rc;
	rc = pm_send51(&ch, words);
	if (rc)
		goto stop;
	/* Разделяем захват и доставку без зависимости от планировщика. */
	cancel_delayed_work_sync(&w.poll);
	{
		guard(spinlock_irqsave)(&w.lock);
		set = 0;
		clr = RX52 | BIT(3);
		if (test == 2)
			w.deadline = ktime_get();
		captured = collect52(&w);
		if (test == 1)
			w.deadline = ktime_get();
	}
	poll52(&w.poll.work);
	pr_info("PROBE295 case=%d capture=%d clears=%u tx=%d rc=%d rx=%d pending=%d poisoned=%d neighbor=%d\n",
		test, captured, w.clears, tx, result, rx, w.pm.pending,
		w.pm.poisoned, !!(clr & BIT(3)));
stop:
	pm_stop51(&ch);
	return rc;
}

static int __init probe295_init(void)
{
	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	for (int i = 0; i < 3; i++)
		if (run295(i))
			return -EINVAL;
	return -ENODEV;
}
module_init(probe295_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt mailbox capture and delivery deadline check");
