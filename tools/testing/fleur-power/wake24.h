/* SPDX-License-Identifier: GPL-2.0 */
/* Включается в единственного владельца WACS2 после miel-rtc.h. */
#include <linux/interrupt.h>
#include <linux/irq.h>
#include <linux/of_irq.h>
#include <linux/pm_wakeup.h>
#include <linux/mfd/mt6358/core.h>

#define WK_PSC MT6358_PSC_TOP_INT_CON0
#define WK_SCK MT6358_SCK_TOP_INT_CON0
#define WK_KEY_STATUS MT6358_PSC_TOP_INT_STATUS0
#define WK_RTC_STATUS MT6358_SCK_TOP_INT_STATUS0
#define WK_KEY BIT(0)
#define WK_RELEASE BIT(MT6358_IRQ_PWRKEY_R - MT6358_IRQ_PWRKEY)
#define WK_CABLE (BIT(MT6358_IRQ_CHRDET - MT6358_IRQ_PWRKEY) | \
		  BIT(MT6358_IRQ_CHRDET_EDGE - MT6358_IRQ_PWRKEY))
#define WK_LK (WK_KEY | WK_RELEASE | WK_CABLE)
#define WK_RTC BIT(0)
#define WK_BASE MIEL_RTC_BASE
#define WK_AL_EN (WK_BASE + RTC_IRQ_EN)
#define WK_AL_MASK (WK_BASE + RTC_AL_MASK)
#define WK_AL(n) (WK_BASE + RTC_AL_SEC + 2 * (n))

static struct {
	bool ready, active, armed, saved, irq_fault, irq_wake, expect_tail;
	int irq, error;
	unsigned int keys, releases, cable, alarms, tails;
	u16 latched;
	u16 psc, sck, en, mask, alarm[RTC_OFFSET_COUNT];
} wk;

static const u16 wk_fields[] = {
	RTC_AL_SEC_MASK, RTC_AL_MIN_MASK, RTC_AL_HOU_MASK, RTC_AL_DOM_MASK,
	0, RTC_AL_MTH_MASK, RTC_AL_YEA_MASK
};

#ifndef MIEL_WAKE_TEST
static int wk_rd(u16 reg, u16 *value)
{
	u32 v;
	int ret = wacs_fetch(reg, &v);

	if (!ret)
		*value = v;
	return ret;
}

static int wk_wr(u16 reg, u16 v)
{
	u32 idle;
	int ret;

	lockdep_assert_held(&wacs_lock);
	/* Разрешены только маски двух источников, их W1C и сравнение RTC. */
	if (reg == WK_KEY_STATUS) {
		if (!v || (v & ~WK_LK))
			return -EPERM;
	} else if (reg == WK_RTC_STATUS) {
		if (v != 1)
			return -EPERM;
	} else if (reg == WK_BASE + RTC_WRTGR_MT6358) {
		return miel_rtc_write(RTC_WRTGR_MT6358, v);
	} else if (reg != WK_PSC && reg != WK_SCK && reg != WK_AL_EN &&
		   reg != WK_AL_MASK && (reg < WK_AL(0) || reg > WK_AL(6) ||
		   (reg & 1) || reg == WK_AL(RTC_OFFSET_DOW))) {
		return -EPERM;
	}

	ret = wacs_ready();
	if (ret)
		return ret;
	wrap_write(BIT(31) | ((u32)(reg >> 1) << 16) | v, WACS2_CMD);
	ret = wait_state(0, &idle);
	if (ret || !(idle & BIT(22)) || idle == U32_MAX) {
		wacs_uncertain = true;
		return ret ?: -EIO;
	}
	return 0;
}
#endif

static int wk_bits(u16 reg, u16 mask, u16 val)
{
	u16 old, after;
	int ret = wk_rd(reg, &old);

	if (ret || !((old ^ val) & mask))
		return ret;
	ret = wk_wr(reg, (old & ~mask) | (val & mask));
	if (!ret)
		ret = wk_rd(reg, &after);
	return ret ?: (((after ^ val) & mask) ? -EIO : 0);
}

static int wk_commit(void)
{
	u16 busy;
	int ret = wk_wr(WK_BASE + RTC_WRTGR_MT6358, 1);

	if (ret)
		return ret;
	return read_poll_timeout(wk_rd, ret, ret || !(busy & RTC_BBPU_CBUSY),
				 50, 100000, false, WK_BASE + RTC_BBPU, &busy) ?: ret;
}

/* Старшие биты регистра будильника используются другими блоками MT6366.
 * Не трогаем DOW, PDN, счётчик времени и питание. Проверяем после WRTGR.
 */
static int wk_program(const u16 *alarm, u16 mask, u16 en)
{
	u16 v;
	int ret, i;

	for (i = 0; i < ARRAY_SIZE(wk_fields); i++) {
		if (!wk_fields[i])
			continue;
		ret = wk_wr(WK_AL(i), alarm[i]);
		if (ret)
			return ret;
	}
	ret = wk_wr(WK_AL_MASK, mask);
	if (!ret)
		ret = wk_wr(WK_AL_EN, en);
	if (!ret)
		ret = wk_commit();
	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(wk_fields); i++) {
		ret = wk_rd(WK_AL(i), &v);
		if (ret || v != alarm[i])
			return ret ?: -EIO;
	}
	ret = wk_rd(WK_AL_MASK, &v);
	if (ret || v != mask)
		return ret ?: -EIO;
	ret = wk_rd(WK_AL_EN, &v);
	return ret ?: (v != en ? -EIO : 0);
}

static int wk_restore(void)
{
	int ret;

	if (!wk.saved)
		return 0;
	ret = wk_bits(WK_SCK, WK_RTC, wk.sck);
	if (!ret)
		ret = wk_program(wk.alarm, wk.mask, wk.en);
	if (!ret)
		wk.saved = wk.armed = false;
	return ret;
}

static int wk_arm(unsigned int seconds)
{
	struct rtc_time now = {}, target;
	u16 a[RTC_OFFSET_COUNT], v;
	int ret, i;

	if (!wk.active || wk.irq_fault || !wk.irq_wake)
		return -ENODEV;
	if (wk.saved || seconds < 10 || seconds > 120)
		return -EBUSY;

	ret = wk_rd(WK_AL_EN, &wk.en);
	if (ret || (wk.en & RTC_IRQ_EN_AL))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_SCK, &wk.sck);
	if (ret || (wk.sck & WK_RTC))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_RTC_STATUS, &v);
	if (ret || (v & WK_RTC))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_BASE + RTC_BBPU, &v);
	if (ret || (v & RTC_BBPU_CBUSY))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_AL_MASK, &wk.mask);
	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(wk_fields); i++) {
		ret = wk_rd(WK_AL(i), &wk.alarm[i]);
		if (ret)
			return ret;
	}
	ret = miel_rtc_read_locked(&now);
	if (ret || rtc_valid_tm(&now))
		return ret ?: -EINVAL;
	rtc_time64_to_tm(rtc_tm_to_time64(&now) + seconds, &target);
	if (target.tm_year > MIEL_RTC_YEAR_OFFSET + RTC_AL_YEA_MASK)
		return -ERANGE;
	a[0] = target.tm_sec;
	a[1] = target.tm_min;
	a[2] = target.tm_hour;
	a[3] = target.tm_mday;
	a[4] = 0;
	a[5] = target.tm_mon + 1;
	a[6] = target.tm_year - MIEL_RTC_YEAR_OFFSET;
	for (i = 0; i < ARRAY_SIZE(wk_fields); i++)
		a[i] = (wk.alarm[i] & ~wk_fields[i]) | (a[i] & wk_fields[i]);

	wk.saved = true;
	ret = wk_program(a, (wk.mask & ~GENMASK(6, 0)) | RTC_AL_MASK_DOW,
			 wk.en | RTC_IRQ_EN_ONESHOT_AL);
	if (!ret)
		ret = wk_bits(WK_SCK, WK_RTC, WK_RTC);
	if (ret)
		return wk_restore() ?: ret;
	wk.armed = true;
	return 0;
}

/* При подключённом USB LK оставляет PSC=0x65 и CHRDET в STATUS.
 * Только W1C событий, разрешённых в исходной маске или включённых нами.
 * Повторно установленный уровень не обслуживаем в цикле.
 */
static int wk_ack_psc(u16 pending)
{
	u16 after;
	int ret;

	if (!pending || (pending & ~(wk.psc | WK_KEY)) || (pending & ~WK_LK))
		return -ENOMSG;
	ret = wk_wr(WK_KEY_STATUS, pending);
	if (!ret)
		ret = wk_rd(WK_KEY_STATUS, &after);
	return ret ?: ((after & pending) ? -EBUSY : 0);
}

static int wk_dispatch(void)
{
	u16 top, status;
	int ret = wk_rd(MT6358_TOP_INT_STATUS0, &top);
	bool handled = false;

	if (ret)
		return ret;
	/* После W1C контроллер EINT может ещё раз доставить сохранённый
	 * уровень. Только один раз, только после известного события и
	 * только если оба статуса и повторное чтение TOP пусты.
	 */
	if (!top && wk.expect_tail) {
		wk.expect_tail = false;
		ret = wk_rd(WK_KEY_STATUS, &status);
		if (ret || status)
			return ret ?: -ENOMSG;
		ret = wk_rd(WK_RTC_STATUS, &status);
		if (ret || status)
			return ret ?: -ENOMSG;
		ret = wk_rd(MT6358_TOP_INT_STATUS0, &top);
		if (ret)
			return ret;
		if (!top) {
			wk.tails++;
			return 0;
		}
	}
	if ((top & ~(BIT(MT6358_PSC_TOP) | BIT(MT6358_SCK_TOP))) ||
	    ((top & BIT(MT6358_SCK_TOP)) && !wk.armed))
		return -ENOMSG;
	if (top & BIT(MT6358_PSC_TOP)) {
		ret = wk_rd(WK_KEY_STATUS, &status);
		if (!ret)
			ret = wk_ack_psc(status);
		if (ret)
			return ret;
		if (status & WK_KEY)
			wk.keys++;
		if (status & WK_RELEASE)
			wk.releases++;
		if (status & WK_CABLE)
			wk.cable++;
		handled = true;
	}
	if (wk.armed && (top & BIT(MT6358_SCK_TOP))) {
		ret = wk_rd(WK_RTC_STATUS, &status);
		if (ret || status != WK_RTC)
			return ret ?: -ENOMSG;
		ret = wk_rd(WK_BASE + RTC_IRQ_STA, &status);
		if (ret || !(status & RTC_IRQ_STA_AL))
			return ret ?: -ENOMSG;
		ret = wk_restore();
		if (!ret)
			ret = wk_wr(WK_RTC_STATUS, WK_RTC);
		if (ret)
			return ret;
		wk.alarms++;
		handled = true;
	}
	wk.expect_tail = handled;
	return handled ? 0 : -ENOMSG;
}

static int wk_claim(void)
{
	u16 top, v;
	int ret = wk_rd(MT6358_TOP_INT_STATUS0, &top);

	if (ret || (top & ~BIT(MT6358_PSC_TOP)))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_PSC, &wk.psc);
	if (ret || ((wk.psc & WK_KEY) && wk.psc != WK_LK))
		return ret ?: -EBUSY;
	ret = wk_rd(WK_KEY_STATUS, &v);
	if (ret)
		return ret;
	if (top || v) {
		if (!top || wk.psc != WK_LK || (v & ~WK_LK) || !v)
			return -EBUSY;
		ret = wk_ack_psc(v);
		if (ret)
			return ret;
		ret = wk_rd(MT6358_TOP_INT_STATUS0, &top);
		if (ret || top)
			return ret ?: -EBUSY;
	}
	/* События до установки IRQ не подтверждают его работоспособность. */
	wk.latched = v;
	wk.expect_tail = !!v;
	wk.tails = 0;
	wk.keys = wk.releases = wk.cable = wk.alarms = 0;
	ret = wk_bits(WK_PSC, WK_KEY, WK_KEY);
	if (ret)
		return wk_bits(WK_PSC, WK_KEY, wk.psc) ?: ret;
	wk.active = true;
	return 0;
}

#ifndef MIEL_WAKE_TEST
static irqreturn_t wk_thread(int irq, void *unused)
{
	int ret;

	pm_wakeup_event(&power_input->dev, 1000);
	guard(mutex)(&wacs_lock);
	ret = wk_dispatch();
	if (ret) {
		wk.irq_fault = true;
		WRITE_ONCE(wk.error, ret);
		disable_irq_nosync(irq);
		pr_warn_ratelimited("miel-wake: IRQ masked: %d\n", ret);
	}
	return IRQ_HANDLED;
}

static int wk_stop(void)
{
	int ret, key;

	if (!wk.irq)
		return 0;
	if (wk.active)
		disable_irq(wk.irq);
	scoped_guard(mutex, &wacs_lock) {
		ret = wk_restore();
		if (wk.active) {
			key = wk_bits(WK_PSC, WK_KEY, wk.psc);
			if (!ret)
				ret = key;
		}
		wk.active = false;
	}
	if (wk.irq_wake)
		disable_irq_wake(wk.irq);
	device_init_wakeup(&power_input->dev, false);
	free_irq(wk.irq, &wk);
	wk.irq = 0;
	wk.irq_wake = false;
	return ret;
}

static int wk_start(void)
{
	struct device_node *np __free(device_node) =
		of_find_node_by_path("/pwrap@1000d000/mt6358-pmic");
	struct device_node *pins __free(device_node) = of_find_node_by_path("/pinctrl");
	struct of_phandle_args irq;
	int ret;

	if (wk.irq || wk.saved || wk.irq_fault)
		return -EBUSY;
	if (!power_input || !miel_rtc_pdev || !is_miel() || !np || !pins ||
	    !of_device_is_compatible(np, "mediatek,mt6358-pmic") ||
	    of_irq_parse_one(np, 0, &irq))
		return -ENODEV;
	ret = irq.np == pins && irq.args_count == 2 && irq.args[0] == 144 &&
	      irq.args[1] == IRQ_TYPE_LEVEL_HIGH ? 0 : -EINVAL;
	of_node_put(irq.np);
	if (ret)
		return ret;
	ret = of_irq_get(np, 0);
	if (ret <= 0)
		return ret ?: -ENODEV;
	wk.irq = ret;
	ret = request_threaded_irq(wk.irq, NULL, wk_thread,
				   IRQF_ONESHOT | IRQF_NO_AUTOEN, "miel-wake", &wk);
	if (ret) {
		wk.irq = 0;
		return ret;
	}
	ret = device_init_wakeup(&power_input->dev, true);
	if (!ret)
		ret = enable_irq_wake(wk.irq);
	if (!ret) {
		wk.irq_wake = true;
		scoped_guard(mutex, &wacs_lock)
			ret = wk_claim();
	}
	if (ret)
		return wk_stop() ?: ret;
	enable_irq(wk.irq);
	return 0;
}

/* Интерфейс диагностики только для root. Параметры модуля сериализованы.
 * Не принимать команды при загрузке модуля или до проверки платы.
 */
static int wk_set(const char *s, const struct kernel_param *kp)
{
	int ret;

	if (!wk.ready || !capable(CAP_SYS_ADMIN))
		return -EPERM;
	if (sysfs_streq(s, "start"))
		ret = wk_start();
	else if (sysfs_streq(s, "stop"))
		ret = wk_stop();
	else {
		guard(mutex)(&wacs_lock);
		if (sysfs_streq(s, "test"))
			ret = wk_arm(12);
		else if (sysfs_streq(s, "backup"))
			ret = wk.keys && wk.releases && wk.alarms ?
				wk_arm(60) : -EAGAIN;
		else if (sysfs_streq(s, "cancel"))
			ret = wk_restore();
		else
			ret = -EINVAL;
	}
	WRITE_ONCE(wk.error, ret);
	return ret;
}

static int wk_get(char *s, const struct kernel_param *kp)
{
	u16 top, psc, pstatus, sck, sstatus, en;
	int ret;

	if (!wk.ready)
		return -ENODEV;
	guard(mutex)(&wacs_lock);
	ret = wk_rd(MT6358_TOP_INT_STATUS0, &top);
	if (!ret)
		ret = wk_rd(WK_PSC, &psc);
	if (!ret)
		ret = wk_rd(WK_KEY_STATUS, &pstatus);
	if (!ret)
		ret = wk_rd(WK_SCK, &sck);
	if (!ret)
		ret = wk_rd(WK_RTC_STATUS, &sstatus);
	if (!ret)
		ret = wk_rd(WK_AL_EN, &en);
	if (ret)
		return ret;
	return sysfs_emit(s, "irq=%d wake=%d active=%d keys=%u rtc=%u armed=%d saved=%d fault=%d err=%d top=%04x psc=%04x pstat=%04x sck=%04x sstat=%04x en=%04x latched=%04x released=%u cable=%u tails=%u\n",
			  wk.irq, wk.irq_wake, wk.active, wk.keys, wk.alarms, wk.armed,
			  wk.saved, wk.irq_fault, READ_ONCE(wk.error), top, psc, pstatus, sck, sstatus, en,
			  wk.latched, wk.releases, wk.cable, wk.tails);
}

static const struct kernel_param_ops wk_ops = { .get = wk_get, .set = wk_set };
module_param_cb(wake24, &wk_ops, NULL, 0600);
#endif
