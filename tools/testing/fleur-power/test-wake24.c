// SPDX-License-Identifier: GPL-2.0-only
/* Модель PMIC, без доступа к железу и без установки обработчика прерываний. */
#include <linux/module.h>
#include <linux/iopoll.h>
#include <linux/rtc.h>
#include <linux/mfd/mt6358/registers.h>
#include <linux/mfd/mt6397/rtc.h>

#define MIEL_WAKE_TEST
#define MIEL_RTC_BASE 0x588
#define MIEL_RTC_YEAR_OFFSET 68
static u16 regs[0x1000 / 2];
static unsigned int writes, fail_at;
static int read_error;
static bool stuck;

static int wk_rd(u16 reg, u16 *v)
{
	if (read_error)
		return -EIO;
	if (reg >= sizeof(regs) || (reg & 1))
		return -EINVAL;
	*v = regs[reg / 2];
	return 0;
}

static int wk_wr(u16 reg, u16 v)
{
	if (++writes == fail_at)
		return -EIO;
	if (reg >= sizeof(regs) || (reg & 1))
		return -EINVAL;
	if (reg == MT6358_PSC_TOP_INT_STATUS0) {
		if (!stuck)
			regs[reg / 2] &= ~v;
		if (!regs[reg / 2])
			regs[MT6358_TOP_INT_STATUS0 / 2] &= ~BIT(2);
	} else if (reg == MT6358_SCK_TOP_INT_STATUS0) {
		regs[reg / 2] &= ~v;
	} else
		regs[reg / 2] = v;
	return 0;
}

static int miel_rtc_read_locked(struct rtc_time *tm)
{
	*tm = (struct rtc_time) { .tm_year = 126, .tm_mon = 11, .tm_mday = 31,
				  .tm_hour = 23, .tm_min = 59, .tm_sec = 54 };
	return 0;
}

#include "wake24.h"

#define R(x) regs[(x) / 2]
#define EXPECT(x) do { if (!(x)) { pr_err("V24_FAIL line %d\n", __LINE__); return -EINVAL; } } while (0)

static void reset_model(void)
{
	int i;

	memset(&wk, 0, sizeof(wk));
	memset(regs, 0, sizeof(regs));
	writes = fail_at = read_error = 0;
	stuck = false;
	wk.irq_wake = true;
	R(WK_PSC) = 0x80;
	R(WK_AL_MASK) = 0x1234;
	for (i = 0; i < ARRAY_SIZE(wk_fields); i++)
		R(WK_AL(i)) = 0xa500 + i;
}

static bool restored(void)
{
	int i;

	for (i = 0; i < ARRAY_SIZE(wk_fields); i++)
		if (R(WK_AL(i)) != 0xa500 + i)
			return false;
	return !wk.saved && !wk.armed && R(WK_AL_MASK) == 0x1234 &&
	       !R(WK_AL_EN) && !R(WK_SCK);
}

static int __init wake_test_init(void)
{
	unsigned int i;

	reset_model();
	read_error = 1;
	EXPECT(wk_claim() == -EIO && !writes);
	read_error = 0;
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_BUCK_TOP);
	EXPECT(wk_claim() == -EBUSY && !writes);
	R(MT6358_TOP_INT_STATUS0) = 0;
	R(WK_KEY_STATUS) = 1;
	EXPECT(wk_claim() == -EBUSY && !writes);
	R(WK_KEY_STATUS) = 0;
	EXPECT(!wk_claim() && R(WK_PSC) == 0x81);
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_PSC_TOP);
	R(WK_KEY_STATUS) = 9;
	EXPECT(wk_dispatch() == -ENOMSG && !wk.keys && R(WK_KEY_STATUS) == 9);
	R(WK_KEY_STATUS) = 1;
	EXPECT(!wk_dispatch() && wk.keys == 1 && !R(WK_KEY_STATUS));
	EXPECT(!wk_dispatch() && wk.tails == 1 && wk.keys == 1);
	EXPECT(wk_dispatch() == -ENOMSG && wk.keys == 1);
	R(WK_AL_EN) = RTC_IRQ_EN_AL;
	EXPECT(wk_arm(12) == -EBUSY && !wk.saved && R(WK_AL_EN) == RTC_IRQ_EN_AL);
	R(WK_AL_EN) = 0;
	R(WK_SCK) = 1;
	EXPECT(wk_arm(12) == -EBUSY && !wk.saved);
	R(WK_SCK) = 0;
	EXPECT(!wk_arm(12) && wk.armed && R(WK_SCK) == 1);
	EXPECT(R(WK_AL(0)) == 0xa506 && R(WK_AL(6)) == (0xa500 | 59));
	EXPECT(R(WK_AL(4)) == 0xa504 && R(WK_AL_MASK) == 0x1210);
	EXPECT(wk_arm(12) == -EBUSY);
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_SCK_TOP);
	R(WK_RTC_STATUS) = 1;
	R(WK_BASE + RTC_IRQ_STA) = 1;
	EXPECT(!wk_dispatch() && wk.alarms == 1 && !R(WK_RTC_STATUS) && restored());
	EXPECT(!wk_arm(60) && !wk_restore() && restored());
	pr_info("V24_POWER_RTC_OK rollover busy w1c cancel\n");
	for (i = 1; i <= 10; i++) {
		reset_model();
		EXPECT(!wk_claim());
		fail_at = writes + i;
		EXPECT(wk_arm(12) == -EIO && restored());
	}
	pr_info("V24_RESTORE_OK 10 faults\n");
	reset_model();
	EXPECT(WK_LK == 0x65);
	R(WK_PSC) = 0x65;
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_PSC_TOP);
	R(WK_KEY_STATUS) = 0x2d;
	EXPECT(wk_claim() == -EBUSY && !writes);
	R(WK_KEY_STATUS) = 0x25;
	stuck = true;
	EXPECT(wk_claim() == -EBUSY && !wk.active && writes == 1);
	stuck = false;
	EXPECT(!wk_claim() && wk.latched == 0x25 && writes == 2);
	EXPECT(!wk.keys && !wk.releases && !wk.cable && !wk.alarms);
	EXPECT(R(WK_PSC) == 0x65 && !R(WK_KEY_STATUS));
	EXPECT(!wk_dispatch() && wk.tails == 1 && writes == 2);
	EXPECT(!wk.keys && !wk.releases && !wk.cable && !wk.alarms);
	EXPECT(wk_dispatch() == -ENOMSG && wk.tails == 1);
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_PSC_TOP);
	R(WK_KEY_STATUS) = 0x60;
	EXPECT(!wk_dispatch() && wk.cable == 1 && !wk.keys && !wk.releases);
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_PSC_TOP);
	R(WK_KEY_STATUS) = 1;
	EXPECT(!wk_dispatch() && wk.keys == 1 && !wk.releases);
	R(WK_AL_EN) = 0xc;
	EXPECT(!wk_arm(12) && R(WK_AL_EN) == 0xd);
	R(MT6358_TOP_INT_STATUS0) = BIT(MT6358_PSC_TOP) | BIT(MT6358_SCK_TOP);
	R(WK_KEY_STATUS) = 4;
	R(WK_RTC_STATUS) = 1;
	R(WK_BASE + RTC_IRQ_STA) = 1;
	EXPECT(!wk_dispatch() && wk.alarms == 1 && wk.keys == 1 && wk.releases == 1);
	EXPECT(R(WK_AL_EN) == 0xc && R(WK_PSC) == 0x65 && !wk.saved);
	R(MT6358_TOP_INT_STATUS0) = 0;
	EXPECT(!wk_dispatch() && wk.tails == 2 && wk.alarms == 1);
	EXPECT(wk_dispatch() == -ENOMSG);
	wk.expect_tail = true;
	R(WK_KEY_STATUS) = 0x8;
	EXPECT(wk_dispatch() == -ENOMSG && R(WK_KEY_STATUS) == 0x8);
	wk.expect_tail = true;
	R(WK_KEY_STATUS) = 0;
	R(WK_RTC_STATUS) = 0x1;
	EXPECT(wk_dispatch() == -ENOMSG && R(WK_RTC_STATUS) == 0x1);
	pr_info("V24_EINT_OK stale duplicate pending unknown\n");
	pr_info("V24_LK_OK 0x65 latched unknown stuck cable press release rtc\n");
	return 0;
}

module_init(wake_test_init);
MODULE_DESCRIPTION("Miel Power and RTC wake register model");
MODULE_LICENSE("GPL");
