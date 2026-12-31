/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/sched.h>

#include <linux/reboot.h>
#include <linux/suspend.h>
#include <linux/umh.h>

static bool vcm_blocked, vcm_fault, vcm_paused;
static int vcm_rc;
static DEFINE_MUTEX(vcm_gate);

/* До выдачи EN отметка уже сохранена на диске. Путь и обе команды
 * зафиксированы здесь, аргументы из устройства не передаются. */
static int session_mark(bool start)
{
	char *argv[] = { "/usr/local/lib/miel-camera/af-state",
			 start ? "begin" : "finish", NULL };
	char *envp[] = { NULL };

	return call_usermodehelper(argv[0], argv, envp, UMH_WAIT_PROC);
}

/* Владелец WACS2 не берёт блокировок шины объектива. Поток
 * камеры завершает его до освобождения отображений платы. */
static DECLARE_COMPLETION(vcm_startup);
static DECLARE_COMPLETION(vcm_finished);
static bool vcm_live, vcm_stop, vcm_join, vcm_check_pending;
static u64 vcm_progress;

static bool supply_allowed(void)
{
	return display_on(board_live) && READ_ONCE(vcm_progress) + 450000 > time_us();
}

static bool stop_requested(void)
{
	return READ_ONCE(vcm_stop) || READ_ONCE(vcm_paused) || !display_on(board_live);
}

static void grant_lens(void)
{
	smp_store_release(&vcm_live, true);
	complete(&vcm_startup);
}

static void revoke_lens(void)
{
	smp_store_release(&vcm_live, false);
}

static void hold_commands(bool hold)
{
	smp_store_release(&vcm_check_pending, hold);
}

static bool lens_healthy(void)
{
	/* Это ожидание только в потоке камеры. Контроль питания
	 * не ждёт ни завершения I²C, ни очередного кадра. */
	while (smp_load_acquire(&vcm_check_pending)) {
		if (!smp_load_acquire(&vcm_live) || !supply_allowed())
			return false;
		usleep_range(40, 75);
	}
	return smp_load_acquire(&vcm_live) && display_on(board_live);
}

/* На этой плате CPU 0 обслуживает накопитель, дисплей, Wi-Fi и модем.
 * CPU 6 выбран по задержкам в окне пуска. Маски IRQ не меняем. */
#define VIBR_CPU 6

/* Первые 100 мс по-прежнему только CPU 6. Разрешаем планировщику
 * выбрать свободное большое ядро один раз, когда WACS2 уже отдана.
 * Не меняем политики очередей, приоритет и маски других потоков. */
static int runtime_cpus(void)
{
	cpumask_t mask;

	if (nr_cpu_ids <= 7 || !cpu_online(7))
		return cpu_online(VIBR_CPU) ? 0 : -ENODEV;
	cpumask_clear(&mask);
	cpumask_set_cpu(VIBR_CPU, &mask);
	cpumask_set_cpu(7, &mask);
	return set_cpus_allowed_ptr(current, &mask);
}

#include "watch.h"

static int watch_thread(void *unused)
{
	struct pulse p = {};
	struct lens_io io = {};
	int ret, cpu = -1;

	ret = VIBR_CPU < nr_cpu_ids && cpu_online(VIBR_CPU) ?
		set_cpus_allowed_ptr(current, cpumask_of(VIBR_CPU)) : -ENODEV;
	sched_set_fifo_low(current);
	mutex_lock(&vcm_gate);
	if (!ret) {
		cpu = get_cpu();
		put_cpu();
		if (cpu != VIBR_CPU)
			ret = -ENODEV;
	}
	if (!ret)
		ret = READ_ONCE(vcm_paused) ? -ECANCELED : lens_begin(&io);
	if (!ret) {
		ret = pulse_once(&io, &p);
		lens_end(&io);
	}
	mutex_unlock(&vcm_gate);
	vcm_rc = ret ?: (p.restored ? 0 : -EIO);
	pr_info("guard cpu=%d\n", cpu);
	pr_info("pause cpu=%d shared=%u max_private_us=%llu max_share_us=%llu last_release_us=%llu sleep_us=%llu busy=%u retries_us=%llu longest_begin_us=%llu\n",
		raw_smp_processor_id(), p.last_share, p.max_private_us, p.max_share_us,
		p.pause.before_us, p.pause.nap_us, p.pause.busy, p.pause.retry_us, p.pause.begin_us);
	if (p.issued && !p.restored)
		pr_crit("VIBR shutdown or OCFB restore not confirmed rc=%d\n", ret);
	pr_info("VIBR rc=%d issued=%u CON1=%04x CON2=%04x samples=%llu ready_us=%u lost=%u stop_us=%llu first_off_us=%llu off_us=%llu\n",
		ret, p.issued, p.armed.qi, p.armed.cfg, p.samples, p.ready_us, p.lost,
		p.end_us, p.first_off_us, p.clear_us);
	pr_info("last sample cfg=%04x DA=%u da_us=%llu OC=%u oc_us=%llu IRQ=%u irq_us=%llu qi=%04x qi_us=%llu\n",
		p.cfg, p.da_seen, p.cfg_us, p.raw, p.raw_us, p.irq, p.irq_us, p.qi, p.qi_us);
	pr_info("restored=%u final EN=%04x QI=%04x ANA=%04x cfg=%04x OC=%u IRQ=%u enabled=%u masked=%u\n",
		p.restored, p.after.en, p.after.qi, p.after.ana, p.after.cfg,
		!!p.after.oc, !!p.after.irq, !!p.after.enabled, !!p.after.masked);
	pr_info("observed DA=%u OC=%u IRQ=%u granted_us=%u max_pause_us=%llu handoffs=%llu\n",
		p.da_seen || p.post_da, p.raw || p.post_oc, p.irq || p.post_irq,
		p.grant_us, p.max_gap_us, p.handoffs);
	complete_all(&vcm_startup);
	kthread_complete_and_exit(&vcm_finished, 0);
}

/* Единственный инициатор и ожидающий — поток захвата. */
static void lens_off(void)
{
	if (!vcm_join)
		return;
	WRITE_ONCE(vcm_stop, true);
	wait_for_completion(&vcm_finished);
	vcm_join = false;
	if (vcm_rc || vcm_fault || session_mark(false)) {
		vcm_blocked = true;
		pr_err("AF blocked after fault, fixed focus only (power=%d motor=%d)\n",
		       vcm_rc, vcm_fault);
	}
}

static int lens_on_supply(void)
{
	struct task_struct *task;

	if (vcm_join || vcm_blocked || READ_ONCE(vcm_paused))
		return -EALREADY;
	if (session_mark(true)) {
		vcm_blocked = true;
		pr_err("AF interlock active or unavailable, fixed focus only\n");
		return -EACCES;
	}
	reinit_completion(&vcm_startup);
	reinit_completion(&vcm_finished);
	hold_commands(false);
	WRITE_ONCE(vcm_stop, false);
	vcm_rc = -EINPROGRESS;
	vcm_fault = false;
	WRITE_ONCE(vcm_progress, time_us());
	task = kthread_run(watch_thread, NULL, "miel-vibr-guard");
	if (IS_ERR(task)) {
		vcm_blocked = true;
		return PTR_ERR(task);
	}
	vcm_join = true;
	wait_for_completion(&vcm_startup);
	if (lens_healthy())
		return 0;
	lens_off();
	return -EIO;
}

/* Остановить регулятор до заморозки процессов или выключения платы.
 * Общий мьютекс удерживается только потоком контроля во время питания. */
static int suspend_supply(struct notifier_block *nb, unsigned long event, void *unused)
{
	if (event == PM_POST_SUSPEND || event == PM_POST_HIBERNATION ||
	    event == PM_POST_RESTORE) {
		WRITE_ONCE(vcm_paused, false);
		return NOTIFY_OK;
	}
	WRITE_ONCE(vcm_paused, true);
	mutex_lock(&vcm_gate);
	mutex_unlock(&vcm_gate);
	return NOTIFY_OK;
}

static int reboot_supply(struct notifier_block *nb, unsigned long event, void *unused)
{
	return suspend_supply(nb, PM_SUSPEND_PREPARE, unused);
}

static struct notifier_block vcm_pm = { .notifier_call = suspend_supply };
static struct notifier_block vcm_reboot = { .notifier_call = reboot_supply };
