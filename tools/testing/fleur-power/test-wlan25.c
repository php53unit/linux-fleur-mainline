// SPDX-License-Identifier: GPL-2.0-only
/* Временный модуль, не входит в образ телефона. */
#include <linux/fs.h>
#include <linux/interrupt.h>
#include <linux/irq.h>
#include <linux/irqdesc.h>
#include <linux/magic.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/sched.h>
#include <linux/suspend.h>

struct wake_line {
	unsigned int irq;
	unsigned long hwirq;
	const char *name;
	bool held;
};

static struct wake_line lines[] = {
	{ 178, 317, "wlan0" },
	{ 180, 196, "CCIF_AP_DATA" },
};

static bool consumed, changed, restored;
static unsigned int deep_pid;
module_param(consumed, bool, 0444);
module_param(changed, bool, 0444);
module_param(restored, bool, 0444);
module_param(deep_pid, uint, 0400);

#ifdef PM25_VIRT
#include "test-irq25.h"
#endif

/* pm_test_level не экспортируется. Проверяем и при PREPARE. */
static bool contains(const char *path, const char *wanted)
{
	char buf[256];
	loff_t pos = 0;
	struct file *f;
	ssize_t n = 0;

	f = filp_open(path, O_RDONLY | O_NOFOLLOW, 0);
	if (IS_ERR(f))
		return false;
	if (f->f_inode->i_sb->s_magic == SYSFS_MAGIC)
		n = kernel_read(f, buf, sizeof(buf) - 1, &pos);
	filp_close(f, NULL);
	if (n < 1 || n >= sizeof(buf) - 1)
		return false;
	buf[n] = 0;
	return strstr(buf, wanted);
}

static bool selected(void)
{
	if (!contains("/sys/power/mem_sleep", "[deep]"))
		return false;
	if (!deep_pid)
		return contains("/sys/power/pm_test", "[core]") ||
		       contains("/sys/power/pm_test", "[processors]");
	if (deep_pid < 2 || !contains("/sys/power/pm_test", "[none]"))
		return false;
#ifndef PM25_VIRT
	if (!contains("/sys/module/miel_pwrap/parameters/wake24",
		      "armed=1 saved=1 fault=0 err=0 top=0000"))
		return false;
#endif
	return true;
}

static bool matches(struct wake_line *line, unsigned int depth)
{
	struct irq_data *data = irq_get_irq_data(line->irq);
	struct irq_desc *desc;
	struct irqaction *action;
	unsigned long flags;
	bool ok;

	if (!data)
		return false;
	desc = irq_data_to_desc(data);
	raw_spin_lock_irqsave(&desc->lock, flags);
	action = desc->action;
	ok = action && !action->next && action->name &&
	     !strcmp(action->name, line->name) && !(action->flags & IRQF_NO_SUSPEND) &&
	     data->chip && data->chip->name && desc->wake_depth == depth &&
	     irqd_is_wakeup_set(data) == !!depth;
#ifdef PM25_VIRT
	ok = ok && data->chip == &test_chip;
#else
	ok = ok && data->hwirq == line->hwirq && !strcmp(data->chip->name, "GICv3") &&
	     irqd_get_trigger_type(data) == IRQ_TYPE_LEVEL_HIGH;
#endif
	raw_spin_unlock_irqrestore(&desc->lock, flags);
	return ok;
}

static int restore_wake(void)
{
	int i;

	changed = false;
	restored = true;
	for (i = ARRAY_SIZE(lines) - 1; i >= 0; i--) {
		struct wake_line *line = &lines[i];

		if (line->held && !enable_irq_wake(line->irq))
			line->held = false;
		changed |= line->held;
		if (line->held || !matches(line, 1))
			restored = false;
	}
	return restored ? 0 : -EIO;
}

static int pm25_notify(struct notifier_block *nb, unsigned long event, void *p)
{
	int ret = 0;
	size_t i;

	if (event == PM_SUSPEND_PREPARE) {
		if (consumed || !selected() || (deep_pid && deep_pid != task_pid_nr(current)))
			return notifier_from_errno(-EPERM);
		consumed = true;
		for (i = 0; i < ARRAY_SIZE(lines); i++) {
			struct wake_line *line = &lines[i];

			ret = -EBUSY;
#ifdef PM25_VIRT
			if (fail_second && i == 1)
				goto rollback;
#endif
			if (!matches(line, 1))
				goto rollback;
			ret = disable_irq_wake(line->irq);
			if (ret)
				goto rollback;
			changed = true;
			line->held = true;
			if (!matches(line, 0)) {
				ret = -EIO;
				goto rollback;
			}
		}
		pr_info("PM25 wake paused wlan0 CCIF_AP_DATA\n");
		return NOTIFY_OK;
	}
	if (event == PM_POST_SUSPEND && changed) {
		ret = restore_wake();
		if (ret)
			pr_err("PM25 wake restore failed: %d\n", ret);
		else
			pr_info("PM25 wake restored wlan0 CCIF_AP_DATA\n");
	}
	return NOTIFY_DONE;

rollback:
	/* После отказа своего PREPARE вызова POST не будет. */
	if (restore_wake())
		ret = -EIO;
	return notifier_from_errno(ret);
}

static struct notifier_block pm25_nb = {
	.notifier_call = pm25_notify,
};

static int __init pm25_init(void)
{
	int ret;

	if (!selected())
		return -EPERM;
#ifdef PM25_VIRT
	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	ret = test_create();
	if (ret)
		return ret;
#else
	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
#endif
	ret = matches(&lines[0], 1) && matches(&lines[1], 1) ?
		register_pm_notifier(&pm25_nb) : -ENODEV;
#ifdef PM25_VIRT
	if (ret)
		test_destroy();
#endif
	return ret;
}

static void __exit pm25_exit(void)
{
	unregister_pm_notifier(&pm25_nb);
	if (changed && restore_wake())
		pr_err("PM25 wake not restored\n");
#ifdef PM25_VIRT
	test_destroy();
#endif
}

module_init(pm25_init);
module_exit(pm25_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Miel one-shot WLAN and CCIF wake diagnostic");
