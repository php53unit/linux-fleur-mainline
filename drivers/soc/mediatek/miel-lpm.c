// SPDX-License-Identifier: GPL-2.0-only
/* MT6781. Только явный диагностический профиль Miel, без владельца SSPM вход закрыт. */
#define pr_fmt(fmt) "miel-lpm: " fmt

#include <linux/miel-lpm.h>
#ifdef MIEL_LPM
#include <linux/cpu.h>
#include <linux/cpu_pm.h>
#include <linux/cpuidle.h>
#include <linux/module.h>
#include <linux/of_address.h>
#include <linux/psci.h>
#include <linux/random.h>
#include <linux/suspend.h>
#include <linux/tick.h>

#include "miel-lpm-sspm.h"

static bool enable, uart;
module_param(enable, bool, 0400);
module_param(uart, bool, 0400);

static bool profile, acquired, armed, closing;
static const struct miel_lpm_owner *owner;
static struct miel_lpm_port port;
static bool poisoned;
static u16 tag;
static DEFINE_RAW_SPINLOCK(round_lock);
static struct miel_round round;

/* Регистрация и отключение владельца исключены на всём пути suspend. */
int miel_lpm_attach(const struct miel_lpm_owner *ops)
{
	struct resource res;
	unsigned int flags;
	int ret = 0;

	if (!profile || !ops || !ops->dev || !ops->acquire ||
	    !ops->release || !ops->dev->driver ||
	    strcmp(ops->dev->driver->name, "miel-sspm-ctrl") ||
	    !of_device_is_compatible(ops->dev->of_node, "xiaomi,miel-v23-sspm") ||
	    of_address_to_resource(ops->dev->of_node, 0, &res) ||
	    res.start != 0x10400000 || resource_size(&res) != MIEL_SBUF_END)
		return -ENODEV;

	flags = lock_system_sleep();
	if (owner)
		ret = -EBUSY;
	else
		owner = ops;
	unlock_system_sleep(flags);
	return ret;
}
EXPORT_SYMBOL_GPL(miel_lpm_attach);

void miel_lpm_detach(const struct miel_lpm_owner *ops)
{
	unsigned int flags = lock_system_sleep();

	if (owner == ops)
		owner = NULL;
	unlock_system_sleep(flags);
}
EXPORT_SYMBOL_GPL(miel_lpm_detach);

bool miel_lpm_uart_enabled(void)
{
	return tag && uart && pm_debug_messages_on &&
	       (pm_suspend_target_state == PM_SUSPEND_MEM ||
		(profile && pm_suspend_target_state == PM_SUSPEND_TO_IDLE));
}

static int mark(enum miel_lpm_step step, int rc)
{
	struct miel_lpm_frame f;

	miel_lpm_frame_init(&f, tag, step, raw_smp_processor_id(), rc);
	return miel_lpm_tx((const u8 *)&f, sizeof(f));
}

void miel_lpm_psci(const char *step, int rc)
{
	if (!miel_lpm_uart_enabled())
		return;
	if (!strcmp(step, "psci_call"))
		mark(LPM_SYSTEM_CALL, rc);
	else if (!strcmp(step, "psci_reject"))
		mark(LPM_SYSTEM_REJECT, rc);
	else if (!strcmp(step, "psci_return"))
		mark(LPM_SYSTEM_RETURN, rc);
}

static int begin(void)
{
	int cpu;

	if (!profile || !owner || !miel_lpm_uart_enabled() || poisoned)
		return -ENODEV;
	if (ktime_get_boottime_seconds() <= 60 || num_online_cpus() != MIEL_CPUS ||
	    pm_wakeup_pending())
		return -EBUSY;
	for_each_online_cpu(cpu) {
		struct cpuidle_device *dev = per_cpu(cpuidle_devices, cpu);
		struct cpuidle_driver *drv = dev ? cpuidle_get_cpu_driver(dev) : NULL;

		if (cpu >= MIEL_CPUS || !drv || !dev->enabled ||
		    strcmp(drv->name, "psci_idle"))
			return -ENODEV;
	}

	return miel_mcdi_acquire(owner, &port, &acquired);
}

static void end(void)
{
	miel_mcdi_release(owner, &port, &acquired, &poisoned);
}

static bool cluster_ready(void)
{
	return miel_ready(&port) && !pm_wakeup_pending();
}

static const struct miel_lpm_actions actions = {
	.ready = cluster_ready,
	.cluster_enter = cpu_cluster_pm_enter,
	.cluster_exit = cpu_cluster_pm_exit,
	.mark = mark,
};

static int prepare_late(void)
{
	int ret;

	if (!cluster_ready())
		return -EBUSY;
	ret = mark(LPM_READY, 0);
	if (ret)
		return ret;
	closing = false;
	round = (struct miel_round){};
	/* Публикуем очищенную маску и проверенный буфер до входа CPU. */
	smp_store_release(&armed, true);
	return 0;
}

static void restore_early(void)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&round_lock, flags);
	if (armed) {
		WRITE_ONCE(armed, false);
		mark(LPM_DONE, round.error);
	}
	raw_spin_unlock_irqrestore(&round_lock, flags);
}

static const struct platform_s2idle_ops ops = {
	.begin = begin,
	.prepare_late = prepare_late,
	.restore_early = restore_early,
	.end = end,
};

/* На 6.18 syscore_suspend рассчитан на один online CPU. Для кластера
 * используем парные уведомления после последнего cpu_pm_enter и перед
 * первым cpu_pm_exit. Остальные CPU не ждут друг друга с выключенными IRQ.
 */
static void abort_round(int rc)
{
	if (!round.error) {
		WRITE_ONCE(round.error, rc);
		if (armed)
			mark(LPM_ABORT, rc);
	}
}

bool miel_lpm_idle(void)
{
	unsigned int cpu = smp_processor_id();
	int ret;
	bool entered, wake = false;

	/* Парный барьер для публикации из prepare_late. */
	if (!smp_load_acquire(&armed))
		return false;

	tick_freeze();
	stop_critical_timings();
	ret = cpu_pm_enter();
	entered = !ret;
	raw_spin_lock(&round_lock);
	if (!armed || closing || !idle_should_enter_s2idle())
		goto out;
	if (!ret)
		ret = miel_before_suspend(&round, &actions, cpu);
	if (!ret) {
		raw_spin_unlock(&round_lock);
		/* cpu_suspend() ARM64 сам выполняет ct_cpuidle_enter/exit. */
		ret = psci_cpu_suspend_enter(MIEL_IDLE_STATE);
		raw_spin_lock(&round_lock);
		ret = miel_after_suspend(&round, &actions, cpu, ret);
	}
	if (ret && !round.error && armed) {
		abort_round(ret);
		wake = true;
	}
out:
	raw_spin_unlock(&round_lock);
	if (entered)
		cpu_pm_exit();
	start_critical_timings();
	tick_unfreeze();
	if (wake)
		pm_system_wakeup();
	return true;
}

int miel_lpm_result(void)
{
	unsigned long flags;
	unsigned int i;
	int ret;

	if (!READ_ONCE(armed))
		return 0;
	/* wake_up_all_idle_cpus() не ждёт возврата остальных CPU из PSCI.
	 * Закрываем вход до снятия удержания UART и SSPM.
	 */
	raw_spin_lock_irqsave(&round_lock, flags);
	closing = true;
	raw_spin_unlock_irqrestore(&round_lock, flags);
	for (i = 0; i < 10000 && READ_ONCE(round.inside); i++)
		udelay(10);
	raw_spin_lock_irqsave(&round_lock, flags);
	if (round.inside) {
		poisoned = true;
		abort_round(-ETIMEDOUT);
	} else if (!round.reached) {
		abort_round(-EAGAIN);
	}
	ret = round.error;
	raw_spin_unlock_irqrestore(&round_lock, flags);
	return ret;
}

static bool __init booted_a(void)
{
	static const char key[] = "androidboot.slot_suffix=";
	const char *s = strstr(saved_command_line, key);

	if (!s || (s != saved_command_line && s[-1] != ' '))
		return false;
	s += strlen(key);
	return !strncmp(s, "_a", 2) && (!s[2] || s[2] == ' ') && !strstr(s, key);
}

static int __init miel_lpm_init(void)
{
	struct device_node *lpm __free(device_node) = of_find_node_by_path("/mtk_lpm");
	struct device_node *idle __free(device_node) =
		of_find_node_by_path("/cpus/idle-states/s2idle");
	struct device_node *psci __free(device_node) = of_find_node_by_path("/psci");
	u32 state;

	if ((!uart && !enable) || !booted_a() || !of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return 0;
	tag = get_random_u16() ?: 1;
	pr_info("UART tag=%04x requested=%d\n", tag, uart);
	if (!enable)
		return 0;
	/* При ошибке профиля не подставляем deep вместо запрошенного s2idle. */
	s2idle_set_ops(&ops);
	if (mem_sleep_default == PM_SUSPEND_MAX)
		mem_sleep_current = PM_SUSPEND_TO_IDLE;
	if (!uart || !of_device_is_compatible(lpm, "mediatek,mtk-lpm") ||
	    of_property_match_string(lpm, "suspend-method", "s2idle") != 0 ||
	    of_property_match_string(lpm, "cpupm-method", "mcu") != 0 ||
	    !of_device_is_compatible(idle, "mediatek,idle-state") ||
	    of_property_read_u32(idle, "arm,psci-suspend-param", &state) ||
	    state != MIEL_IDLE_STATE || !psci_ops.cpu_suspend ||
	    !psci_power_state_is_valid(state) || !miel_psci_power_down(state) ||
	    of_property_match_string(psci, "method", "smc") != 0) {
		pr_warn("unexpected MT6781 LPM profile\n");
		return -ENODEV;
	}
	profile = true;
	pr_info("s2idle requires SSPM, wake routing and UART\n");
	return 0;
}
late_initcall_sync(miel_lpm_init);
#endif
