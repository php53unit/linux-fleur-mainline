// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/mailbox_controller.h>
#include <linux/mailbox_client.h>
#include "channel51.h"

static int calls, sent, done, last;
static bool stale;
static u64 lease297(struct mbox_chan *ch) { return 1; }
static int ready297(struct mbox_chan *ch) { return stale ? -ESTALE : 0; }
static void stop297(struct mbox_chan *ch) {}
static int submit297(struct mbox_chan *ch, void *msg)
{
	sent++;
	return 0;
}

static int send297(struct mbox_chan *ch, void *msg)
{
	calls++;
	last = pm_send51(ch, msg);
	return last;
}

static void done297(struct mbox_client *cl, void *msg, int rc)
{
	done++;
}

static const struct mbox_chan_ops ops297 = {
	.startup = pm_start51, .shutdown = pm_stop51, .send_data = send297,
};

static int run297(struct mbox_chan *ch, struct mbox_client *cl, bool repeat)
{
	static struct pm51 pm;
	struct pm51 initial = { .lease = lease297, .ready = ready297,
		.submit = submit297, .stop = stop297 };
	static u32 on[] = { 0x201, 0x1c58, 1, 1, 0 }, off[] = { 0x201, 0x1c58, 0, 1, 0 };
	int rc, token, queued, closed;

	pm = initial;

	calls = sent = done = 0;
	stale = false;
	ch->con_priv = &pm;
	rc = mbox_bind_client(ch, cl);
	if (rc)
		return rc;
	rc = mbox_send_message(ch, on);
	if (rc < 0)
		goto out;
	mbox_chan_txdone(ch, pm_finish51(ch, 1, 1, false, false, true));
	stale = repeat;
	token = mbox_send_message(ch, off);
	if (!last)
		mbox_chan_txdone(ch, pm_finish51(ch, 1, 2, false, false, true));
	queued = ch->msg_count;
	mbox_free_channel(ch);
	closed = ch->msg_count;
	/* Новый экземпляр модели, без старых уведомлений. Проверяем очередь ядра. */
	stale = false;
	pm = (struct pm51){ .lease = lease297, .ready = ready297,
		.submit = submit297, .stop = stop297 };
	rc = mbox_bind_client(ch, cl);
	if (rc)
		return rc;
	pr_info("PROBE297 stale=%d token=%d driver=%d calls=%d sent=%d done=%d queued=%d closed=%d rebound=%u\n",
		repeat, token, last, calls, sent, done, queued, closed, ch->msg_count);
out:
	mbox_free_channel(ch);
	return rc;
}

static int test297(struct platform_device *pdev)
{
	struct mbox_chan ch = {};
	struct mbox_client cl = { .dev = &pdev->dev, .tx_done = done297 };
	struct mbox_controller ctl = { .dev = &pdev->dev, .chans = &ch,
		.num_chans = 1, .ops = &ops297, .txdone_irq = true };
	int rc = mbox_controller_register(&ctl);

	if (rc)
		return rc;
	rc = run297(&ch, &cl, false);
	if (!rc)
		rc = run297(&ch, &cl, true);
	mbox_controller_unregister(&ctl);
	return rc;
}

static struct platform_driver drv297 = { .driver.name = "fleur-virt297" };

static int __init probe297_init(void)
{
	struct platform_device *pdev;
	int rc;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	pdev = platform_device_register_simple("fleur-virt297", -1, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	rc = platform_driver_probe(&drv297, test297);
	if (!rc)
		platform_driver_unregister(&drv297);
	platform_device_unregister(pdev);
	return rc ?: -ENODEV;
}
module_init(probe297_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt mailbox queue check");
