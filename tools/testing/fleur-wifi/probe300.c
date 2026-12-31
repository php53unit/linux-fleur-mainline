// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/of.h>
#include <linux/mailbox_controller.h>
#include <linux/mailbox_client.h>

static struct mbox_chan *channel300;
static bool drain300;
static int old_calls, new_calls, status300, fired300;
static u32 msg300[2];

static void delayed300(struct work_struct *work)
{
	fired300++;
	mbox_chan_txdone(channel300, -ECANCELED);
}
static DECLARE_DELAYED_WORK(late300, delayed300);

static void stop300(struct mbox_chan *ch)
{
	if (drain300)
		cancel_delayed_work_sync(&late300);
}

static int send300(struct mbox_chan *ch, void *msg)
{
	/* Время выбрано с запасом. Доставка форсируется после привязки. */
	if (msg == &msg300[0])
		schedule_delayed_work(&late300, 60 * HZ);
	return 0;
}

static void done300(struct mbox_client *cl, void *msg, int rc)
{
	if (msg == &msg300[0])
		old_calls++;
	if (msg == &msg300[1]) {
		new_calls++;
		status300 = rc;
	}
}

static const struct mbox_chan_ops ops300 = {
	.shutdown = stop300, .send_data = send300,
};

static int run300(struct mbox_chan *ch, struct device *dev, bool drain)
{
	struct mbox_client a = { .dev = dev, .tx_done = done300 };
	struct mbox_client b = { .dev = dev, .tx_done = done300 };
	int rc, early, active;

	channel300 = ch;
	drain300 = drain;
	old_calls = new_calls = fired300 = 0;
	status300 = -EINPROGRESS;
	rc = mbox_bind_client(ch, &a);
	if (rc)
		return rc;
	rc = mbox_send_message(ch, &msg300[0]);
	mbox_free_channel(ch);
	if (rc < 0)
		goto out;
	rc = mbox_bind_client(ch, &b);
	if (rc)
		goto out;
	rc = mbox_send_message(ch, &msg300[1]);
	if (rc >= 0) {
		flush_delayed_work(&late300);
		early = new_calls;
		active = ch->active_req == &msg300[1];
		mbox_chan_txdone(ch, 0);
		pr_info("PROBE300 drain=%d fired=%d old=%d early=%d active=%d new=%d status=%d\n",
			drain, fired300, old_calls, early, active, new_calls, status300);
		rc = 0;
	}
	mbox_free_channel(ch);
out:
	cancel_delayed_work_sync(&late300);
	return rc;
}

static int test300(struct platform_device *pdev)
{
	struct mbox_chan ch = {};
	struct mbox_controller ctl = { .dev = &pdev->dev, .chans = &ch,
		.num_chans = 1, .ops = &ops300, .txdone_irq = true };
	int rc = mbox_controller_register(&ctl);

	if (rc)
		return rc;
	rc = run300(&ch, &pdev->dev, false);
	if (!rc)
		rc = run300(&ch, &pdev->dev, true);
	mbox_controller_unregister(&ctl);
	return rc;
}

static struct platform_driver drv300 = { .driver.name = "fleur-virt300" };

static int __init probe300_init(void)
{
	struct platform_device *pdev;
	int rc;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	pdev = platform_device_register_simple("fleur-virt300", -1, NULL, 0);
	if (IS_ERR(pdev))
		return PTR_ERR(pdev);
	rc = platform_driver_probe(&drv300, test300);
	if (!rc)
		platform_driver_unregister(&drv300);
	platform_device_unregister(pdev);
	return rc ?: -ENODEV;
}
module_init(probe300_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur virt mailbox shutdown check");
