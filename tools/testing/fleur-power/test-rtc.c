// SPDX-License-Identifier: GPL-2.0
/* Модель WACS и RTC проверяет тот же код, который компилируется в модуль. */
#define _GNU_SOURCE
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint16_t u16;
typedef uint32_t u32;
typedef int64_t ktime_t;
typedef int64_t time64_t;
#define BIT(n) (1U << (n))
#define U32_MAX UINT32_MAX
#define RTC_TIMESTAMP_BEGIN_1900 (-2208988800LL)
#define WACS2_CMD 0xc20
#define IS_ERR(p) ((intptr_t)(p) < 0)
#define PTR_ERR(p) ((int)(intptr_t)(p))
struct mutex { int unused; };
struct rtc_time { int tm_sec, tm_min, tm_hour, tm_mday, tm_mon, tm_year, tm_wday; };
struct device { int unused; };
struct rtc_device;
struct rtc_class_ops {
	int (*read_time)(struct device *, struct rtc_time *);
	int (*set_time)(struct device *, struct rtc_time *);
};
struct rtc_device {
	const struct rtc_class_ops *ops;
	time64_t range_min, range_max, start_secs;
	bool set_start_time;
};
struct platform_device { struct device dev; void *data; };
struct platform_driver { int (*probe)(struct platform_device *); struct { const char *name; } driver; };
static int wacs_lock;
static bool wacs_uncertain;
static int test_lock(int *lock) { assert(!*lock); *lock = 1; return 0; }
static void test_unlock(int *unused) { assert(wacs_lock); wacs_lock = 0; }
#define guard(type) __attribute__((cleanup(test_unlock))) int test_guard = test_lock
#define lockdep_assert_held(p) assert(*(p))
static u32 regs[0x1000], writes[32], count;
static int read_fail = -1, write_fail = -1, rollover, busy, fail_register;
static ktime_t clock_us;
static struct rtc_device rtc;
static struct platform_device pdev;
static int registered;
static int wacs_ready(void) { return wacs_uncertain ? -EUCLEAN : 0; }
static int wacs_fetch(u16 reg, u32 *val)
{
	assert(wacs_lock);
	if (wacs_uncertain) return -EUCLEAN;
	if (reg == read_fail) return -EIO;
	assert(reg < sizeof(regs) / sizeof(regs[0]));
	if (rollover && reg == 0x592) {
		if (rollover-- == 2) { *val = 59; return 0; }
		regs[reg / 2] = 0;
		regs[(reg + 2) / 2] = 13;
	}
	*val = busy && reg == 0x588 ? BIT(6) : regs[reg / 2];
	return 0;
}
static void wrap_write(u32 cmd, u32 addr)
{
	u32 reg = ((cmd >> 16) & 0x7fff) * 2;
	assert(wacs_lock && addr == WACS2_CMD && (cmd & BIT(31)));
	assert(count < 32 && reg < 0x1000);
	writes[count++] = reg;
	regs[reg / 2] = cmd & 0xffff;
}
static int wait_state(u32 state, u32 *word)
{
	assert(!state);
	*word = BIT(22);
	return write_fail == (int)count ? -ETIMEDOUT : 0;
}
static ktime_t ktime_get(void) { return clock_us; }
static ktime_t ktime_add_ms(ktime_t t, int ms) { return t + ms * 1000; }
static bool ktime_before(ktime_t a, ktime_t b) { return a < b; }
static void usleep_range(int a, int b) { clock_us += a; }
static time64_t mktime64(int y, int m, int d, int h, int min, int s)
{
	struct tm t = { .tm_year = y - 1900, .tm_mon = m - 1, .tm_mday = d,
		.tm_hour = h, .tm_min = min, .tm_sec = s };
	return timegm(&t);
}
static int rtc_month_days(unsigned int month, unsigned int year)
{
	static const int days[] = { 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
	assert(month < 12);
	return days[month] + (month == 1 && (!(year % 4) && (year % 100 || !(year % 400))));
}
static time64_t rtc_tm_to_time64(struct rtc_time *t)
{
	return mktime64(t->tm_year + 1900, t->tm_mon + 1, t->tm_mday,
			t->tm_hour, t->tm_min, t->tm_sec);
}
static void rtc_time64_to_tm(time64_t sec, struct rtc_time *out)
{
	time_t ts = sec;
	struct tm t;
	assert(gmtime_r(&ts, &t));
	*out = (struct rtc_time) { t.tm_sec, t.tm_min, t.tm_hour, t.tm_mday,
		t.tm_mon, t.tm_year, t.tm_wday };
}
static struct rtc_device *devm_rtc_allocate_device(struct device *dev) { return &rtc; }
static int devm_rtc_register_device(struct rtc_device *r) { return fail_register ? -EIO : 0; }
static void platform_set_drvdata(struct platform_device *p, void *d) { p->data = d; }
static void *platform_get_drvdata(struct platform_device *p) { return p->data; }
static int miel_rtc_probe(struct platform_device *p);
static int platform_driver_register(struct platform_driver *d) { registered++; return 0; }
static void platform_driver_unregister(struct platform_driver *d) { registered--; }
static struct platform_device *platform_device_register_simple(const char *name, int id, void *p, int n)
{
	memset(&pdev, 0, sizeof(pdev));
	miel_rtc_probe(&pdev);
	return &pdev;
}
static void platform_device_unregister(struct platform_device *p) { p->data = NULL; }

#include "miel-rtc.h"

static void reset(void)
{
	memset(regs, 0, sizeof(regs));
	count = 0; read_fail = -1; write_fail = -1;
	rollover = busy = fail_register = 0;
	wacs_uncertain = false; clock_us = 0;
	/* 24 декабря 2026, четверг. */
	regs[0x592 / 2] = 59; regs[0x594 / 2] = 12;
	regs[0x596 / 2] = 20; regs[0x598 / 2] = 24;
	regs[0x59a / 2] = 5; regs[0x59c / 2] = 12;
	regs[0x59e / 2] = 58;
}

int main(void)
{
	struct rtc_time t;
	int i;

	reset();
	assert(!miel_rtc_start() && registered == 1);
	assert(!rtc.set_start_time && rtc.range_min == mktime64(1968, 1, 1, 0, 0, 0));
	assert(rtc.range_max == mktime64(2095, 12, 31, 23, 59, 59));
	assert(!miel_rtc_read_time(NULL, &t));
	assert(t.tm_year == 126 && t.tm_mon == 11 && t.tm_mday == 24 && t.tm_wday == 4);
	assert(count == 0 && !wacs_lock);
	rollover = 2;
	assert(!miel_rtc_read_time(NULL, &t) && t.tm_sec == 0 && t.tm_min == 13);
	read_fail = 0x594;
	assert(miel_rtc_read_time(NULL, &t) == -EIO && !wacs_lock);
	miel_rtc_stop();
	assert(!registered);

	reset();
	t = (struct rtc_time) { 1, 2, 3, 24, 11, 126, -1 };
	assert(!miel_rtc_set_time(NULL, &t));
	assert(regs[0x59e / 2] == 58);
	assert(count == 8 && writes[7] == 0x5c2 && regs[0x59a / 2] == 5);
	for (i = 0; i < 7; i++) assert(writes[i] == 0x592U + 2U * i);
	assert(!miel_rtc_read_time(NULL, &t) && t.tm_year == 126 && t.tm_sec == 1);
	t.tm_mon = 12;
	assert(miel_rtc_set_time(NULL, &t) == -EINVAL && count == 8);
	t.tm_mon = 1; t.tm_mday = 29; t.tm_year = 125;
	assert(miel_rtc_set_time(NULL, &t) == -EINVAL && count == 8);

	/* Границы семибитного года, високосный день и отказ без записи. */
	for (i = 0; i < 128; i++) {
		reset();
		t = (struct rtc_time) { 0, 0, 0, 1, 0, 68 + i, -1 };
		assert(!miel_rtc_set_time(NULL, &t));
		assert(regs[0x59e / 2] == (unsigned int)i);
		assert(!miel_rtc_read_time(NULL, &t) && t.tm_year == 68 + i);
	}
	reset();
	t = (struct rtc_time) { 0, 0, 0, 1, 0, 67, -1 };
	assert(miel_rtc_set_time(NULL, &t) == -EINVAL && !count);
	t.tm_year = 196;
	assert(miel_rtc_set_time(NULL, &t) == -EINVAL && !count);
	t = (struct rtc_time) { 0, 0, 0, 29, 1, 128, -1 };
	assert(!miel_rtc_set_time(NULL, &t) && regs[0x59e / 2] == 60);
	assert(!miel_rtc_read_time(NULL, &t) && t.tm_year == 128 && t.tm_mday == 29);

	reset();
	t = (struct rtc_time) { 1, 2, 3, 24, 11, 126, 4 };
	write_fail = 3;
	assert(miel_rtc_set_time(NULL, &t) == -ETIMEDOUT);
	assert(wacs_uncertain && count == 3 && !wacs_lock);
	assert(miel_rtc_read_time(NULL, &t) == -EUCLEAN);

	reset();
	busy = 1;
	assert(miel_rtc_set_time(NULL, &t) == -ETIMEDOUT && count == 8 && !wacs_lock);
	reset();
	read_fail = 0x588;
	assert(miel_rtc_start() == -EIO && !registered);
	reset();
	regs[0x588 / 2] = 0xffff;
	assert(miel_rtc_start() == -EIO && !registered);
	reset();
	fail_register = 1;
	assert(miel_rtc_start() == -ENODEV && !registered);
	puts("MIEL_RTC_TEST_OK");
	return 0;
}
