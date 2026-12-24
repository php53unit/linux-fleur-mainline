// SPDX-License-Identifier: GPL-2.0
/* RTC MT6366 использует единственного владельца WACS2. Будильник не включаем. */
#include <linux/delay.h>
#include <linux/platform_device.h>
#include <linux/rtc.h>
#include <linux/mfd/mt6397/rtc.h>

#define MIEL_RTC_BASE 0x0588
#define MIEL_RTC_COUNT RTC_OFFSET_COUNT
/* LK Miel хранит номер года от 1968. В декабре 2026 счётчик равен 58.
 * Стандартное смещение диапазона RTC даёт ошибку на 60 лет для этого формата.
 */
#define MIEL_RTC_YEAR_OFFSET (1968 - 1900)

static struct platform_device *miel_rtc_pdev;

static int miel_rtc_write(u16 offset, u16 value)
{
	u32 idle;
	int ret;

	lockdep_assert_held(&wacs_lock);
	/* Только счётчик времени и его WRTGR. */
	if ((offset < RTC_TC_SEC || offset > RTC_TC_SEC + 2 * RTC_OFFSET_YEAR ||
	     (offset & 1)) && offset != RTC_WRTGR_MT6358)
		return -EPERM;
	if (offset == RTC_WRTGR_MT6358 && value != 1)
		return -EINVAL;
	ret = wacs_ready();
	if (ret)
		return ret;
	wrap_write(BIT(31) | ((u32)((MIEL_RTC_BASE + offset) >> 1) << 16) |
		   value, WACS2_CMD);
	ret = wait_state(0, &idle);
	if (ret || !(idle & BIT(22)) || idle == U32_MAX) {
		wacs_uncertain = true;
		return ret ? ret : -EIO;
	}
	return 0;
}

static int miel_rtc_read_locked(struct rtc_time *tm)
{
	u32 data[MIEL_RTC_COUNT], sec;
	int i, attempt, ret;

	lockdep_assert_held(&wacs_lock);
	for (attempt = 0; attempt < 3; attempt++) {
		for (i = 0; i < MIEL_RTC_COUNT; i++) {
			ret = wacs_fetch(MIEL_RTC_BASE + RTC_TC_SEC + 2 * i, &data[i]);
			if (ret)
				return ret;
		}
		ret = wacs_fetch(MIEL_RTC_BASE + RTC_TC_SEC, &sec);
		if (ret)
			return ret;
		if (sec >= data[RTC_OFFSET_SEC])
			break;
	}
	if (attempt == 3)
		return -EAGAIN;
	tm->tm_sec = data[RTC_OFFSET_SEC];
	tm->tm_min = data[RTC_OFFSET_MIN];
	tm->tm_hour = data[RTC_OFFSET_HOUR];
	tm->tm_mday = data[RTC_OFFSET_DOM];
	tm->tm_wday = (int)data[RTC_OFFSET_DOW] - 1;
	tm->tm_mon = (int)(data[RTC_OFFSET_MTH] & RTC_TC_MTH_MASK) - 1;
	tm->tm_year = (data[RTC_OFFSET_YEAR] & RTC_AL_YEA_MASK) +
		      MIEL_RTC_YEAR_OFFSET;
	if (tm->tm_sec > 59 || tm->tm_min > 59 || tm->tm_hour > 23 ||
	    tm->tm_mday < 1 || tm->tm_mday > 31 || tm->tm_mon < 0 ||
	    tm->tm_mon > 11 || tm->tm_wday < 0 || tm->tm_wday > 6)
		return -EINVAL;
	return 0;
}

static int miel_rtc_read_time(struct device *dev, struct rtc_time *tm)
{
	int ret;

	guard(mutex)(&wacs_lock);
	ret = miel_rtc_read_locked(tm);
	return ret;
}

static int miel_rtc_set_time(struct device *dev, struct rtc_time *tm)
{
	u16 data[MIEL_RTC_COUNT];
	struct rtc_time normalized;
	u32 bbpu;
	ktime_t end;
	int i, ret;

	if (tm->tm_year < MIEL_RTC_YEAR_OFFSET ||
	    tm->tm_year > MIEL_RTC_YEAR_OFFSET + 127 || tm->tm_mon < 0 ||
	    tm->tm_mon > 11 ||
	    tm->tm_sec < 0 || tm->tm_sec > 59 || tm->tm_min < 0 ||
	    tm->tm_min > 59 || tm->tm_hour < 0 || tm->tm_hour > 23 ||
	    tm->tm_mday < 1 ||
	    tm->tm_mday > rtc_month_days(tm->tm_mon, tm->tm_year + 1900))
		return -EINVAL;
	data[RTC_OFFSET_SEC] = tm->tm_sec;
	data[RTC_OFFSET_MIN] = tm->tm_min;
	data[RTC_OFFSET_HOUR] = tm->tm_hour;
	data[RTC_OFFSET_DOM] = tm->tm_mday;
	rtc_time64_to_tm(rtc_tm_to_time64(tm), &normalized);
	data[RTC_OFFSET_DOW] = normalized.tm_wday + 1;
	data[RTC_OFFSET_MTH] = tm->tm_mon + 1;
	data[RTC_OFFSET_YEAR] = tm->tm_year - MIEL_RTC_YEAR_OFFSET;

	guard(mutex)(&wacs_lock);
	for (i = 0; i < MIEL_RTC_COUNT; i++) {
		ret = miel_rtc_write(RTC_TC_SEC + 2 * i, data[i]);
		if (ret) {
			wacs_uncertain = true;
			return ret;
		}
	}
	ret = miel_rtc_write(RTC_WRTGR_MT6358, 1);
	if (ret) {
		wacs_uncertain = true;
		return ret;
	}
	/* Как в rtc-mt6397: ждём снятия CBUSY после WRTGR. */
	end = ktime_add_ms(ktime_get(), 1000);
	do {
		ret = wacs_fetch(MIEL_RTC_BASE + RTC_BBPU, &bbpu);
		if (ret)
			return ret;
		if (!(bbpu & RTC_BBPU_CBUSY))
			return 0;
		usleep_range(10, 20);
	} while (ktime_before(ktime_get(), end));
	wacs_uncertain = true;
	return -ETIMEDOUT;
}

static const struct rtc_class_ops miel_rtc_ops = {
	.read_time = miel_rtc_read_time,
	.set_time = miel_rtc_set_time,
};

static int miel_rtc_probe(struct platform_device *pdev)
{
	struct rtc_device *rtc;
	int ret;

	rtc = devm_rtc_allocate_device(&pdev->dev);
	if (IS_ERR(rtc))
		return PTR_ERR(rtc);
	rtc->ops = &miel_rtc_ops;
	/* Перевод года уже выполнен, повторное смещение в RTC core не нужно. */
	rtc->range_min = mktime64(1968, 1, 1, 0, 0, 0);
	rtc->range_max = mktime64(2095, 12, 31, 23, 59, 59);
	ret = devm_rtc_register_device(rtc);
	if (!ret)
		platform_set_drvdata(pdev, rtc);
	return ret;
}

static struct platform_driver miel_rtc_driver = {
	.probe = miel_rtc_probe,
	.driver = { .name = "miel-mt6366-rtc" },
};

static int miel_rtc_start(void)
{
	u32 bbpu;
	int ret;

	/* До регистрации проверяем доступность RTC без записи в PMIC. */
	{
		guard(mutex)(&wacs_lock);
		ret = wacs_fetch(MIEL_RTC_BASE + RTC_BBPU, &bbpu);
	}
	if (ret || bbpu == 0xffff)
		return ret ? ret : -EIO;
	ret = platform_driver_register(&miel_rtc_driver);
	if (ret)
		return ret;
	miel_rtc_pdev = platform_device_register_simple("miel-mt6366-rtc", -1, NULL, 0);
	if (IS_ERR(miel_rtc_pdev)) {
		ret = PTR_ERR(miel_rtc_pdev);
		miel_rtc_pdev = NULL;
		platform_driver_unregister(&miel_rtc_driver);
		return ret;
	}
	if (!platform_get_drvdata(miel_rtc_pdev)) {
		platform_device_unregister(miel_rtc_pdev);
		miel_rtc_pdev = NULL;
		platform_driver_unregister(&miel_rtc_driver);
		return -ENODEV;
	}
	return 0;
}

static void miel_rtc_stop(void)
{
	if (!miel_rtc_pdev)
		return;
	platform_device_unregister(miel_rtc_pdev);
	miel_rtc_pdev = NULL;
	platform_driver_unregister(&miel_rtc_driver);
}
