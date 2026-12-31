/* SPDX-License-Identifier: GPL-2.0-only */
static struct delayed_work cutoff254;
static struct completion done254;
static atomic_t line254;
static int mode254, writes254, cuts254, locked254, finishes254;

static int profile49(void) { return 0; }
static int change50(bool on) { return -ENODEV; }

#define stable46 stable254
static int stable254(bool on) { return (atomic_read(&line254) == 1) != on; }
#include "model254_gate.h"
#undef stable46

static void expire254(struct work_struct *work)
{
	/* Модель независимого владельца не берёт блокировку клиента. */
	locked254 = mutex_is_locked(&lock46_254);
	cuts254 = atomic_xchg(&line254, -1) == 1;
	complete(&done254);
}

static int reserve254(const struct request48 *r, struct lease46 *p)
{
	*p = (struct lease46){
		.serial = r->serial, .epoch = r->serial, .token = 1,
		.reg = r->reg, .mask = r->mask, .uv = r->uv, .window_ms = r->window_ms,
		.exclusive = true, .armed = true, .fenced = true, .rollback = mode254 != 0,
	};
	if (p->rollback && !schedule_delayed_work(&cutoff254, msecs_to_jiffies(r->window_ms)))
		return -EBUSY;
	return 0;
}

static int check254(const struct lease46 *p)
{
	return atomic_read(&line254) < 0 ? -ESTALE : 0;
}

static int apply254(const struct lease46 *p, bool on)
{
	if (mode254 == 3)
		wait_for_completion_timeout(&done254, msecs_to_jiffies(2000));
	/* После отзыва (-1) запоздавшая запись уже не может включить линию. */
	if (!on || atomic_cmpxchg(&line254, 0, 1) != 0)
		return -ESTALE;
	writes254++;
	if (mode254 == 1)
		return 0;
	if (!wait_for_completion_timeout(&done254, msecs_to_jiffies(2000)))
		return -ETIME;
	return -ETIMEDOUT;
}

static int expired254(const struct lease46 *p) { return cuts254; }
static int finish254(const struct lease46 *p)
{
	finishes254++;
	return stable254(false);
}

static int run254(void)
{
	static const struct authority48 a = { .reserve = reserve254, .apply = apply254 };
	static const struct backend46 b = {
		.authority = &a, .check = check254, .expired = expired254, .finish = finish254,
	};
	int i;

	for (i = 0; i < 4; i++) {
		int rc, off;

		mode254 = i;
		writes254 = cuts254 = locked254 = finishes254 = 0;
		atomic_set(&line254, 0);
		init_completion(&done254);
		INIT_DELAYED_WORK(&cutoff254, expire254);
		owner46_254 = (struct owner46_254){ .backend = &b };
		caller48_254 = current;
		rc = change46(true);
		caller48_254 = NULL;
		if (!rc)
			wait_for_completion_timeout(&done254, msecs_to_jiffies(2000));
		cancel_delayed_work_sync(&cutoff254);
		off = change46(false);
		printk(KERN_INFO "V254_CUT %d %d %d %d %d %d %d %d %d\n",
		       i, rc, off, writes254, cuts254, locked254, finishes254,
		       atomic_read(&line254) == 1, owner46_254.blocked);
	}
	return 0;
}
