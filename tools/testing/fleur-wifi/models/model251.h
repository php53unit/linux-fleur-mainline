/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/completion.h>
#include <linux/workqueue.h>

struct regulator;
static DEFINE_MUTEX(lock46);
static struct task_struct *caller48, *restore_task50;
static struct { bool blocked, held, backend; } owner46 = { .backend = true };
static struct completion entered251;
static int mode251, off251, put251, on251, pending251, miel_vcn18_commit44;

#define sim251_get_exclusive(dev, name) ((struct regulator *)&on251)
static int sim251_get_drvdata(struct regulator *v) { return miel_vcn18_commit44; }
#define sim251_get_voltage(v) 1800000
#define sim251_is_enabled(v) on251
#define sim251_put(v) (put251++)

static int open50(struct device *dev) { return -ENODEV; }
static void close50(void) {}
static int stable46(bool on) { return on != on251; }

static int sim251_enable(struct regulator *v)
{
	on251 = 1;
	/* Ждём фактического входа работника, без ожидания захвата им mutex. */
	if (!wait_for_completion_timeout(&entered251, msecs_to_jiffies(2000)))
		return -ETIME;
	pending251 = !off251 && caller48 == current;
	return mode251 ? -ETIMEDOUT : 0;
}

static int sim251_disable(struct regulator *v)
{
	if (restore_task50 != current)
		return -EPERM;
	off251++;
	on251 = 0;
	return 0;
}

#include "model251_gate.h"

static void worker251(struct work_struct *work)
{
	complete(&entered251);
	restore47_work(work);
}

static int run251(void)
{
	int i;

	for (i = 0; i < 2; i++) {
		struct restore47 r = {};
		int rc;

		mode251 = i;
		off251 = put251 = on251 = pending251 = 0;
		init_completion(&entered251);
		mutex_init(&r.lock);
		INIT_DELAYED_WORK_ONSTACK(&r.work, worker251);
		rc = start47(NULL, &r);
		flush_delayed_work(&r.work);
		destroy_delayed_work_on_stack(&r.work);
		printk(KERN_INFO "V251_TIMER %d %d %d %d %d %d %d %d\n",
		       i, rc, pending251, off251, put251, on251, r.blocked, r.result);
	}
	return 0;
}
#undef sim251_get_exclusive
#undef sim251_get_voltage
#undef sim251_is_enabled
#undef sim251_put
