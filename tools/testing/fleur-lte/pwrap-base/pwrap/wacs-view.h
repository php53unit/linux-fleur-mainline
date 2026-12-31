/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_WACS_VIEW_H
#define MIEL_WACS_VIEW_H
#include "../view.h"
#include <linux/sched.h>
#include <linux/ktime.h>

/* Используем существующий wacs_lock на весь снимок. Отдельная
 * блокировка после потери ответа касается только новой диагностики. */
static struct miel_view *wacs_client;
static struct task_struct *wacs_task;
static bool wacs_uncertain;

static int wacs_ready(void)
{
	u32 status;

	lockdep_assert_held(&wacs_lock);
	if (wacs_uncertain)
		return -EUCLEAN;
	if (wrap_read(0x9c) != 1 || wrap_read(0xa0) != 1)
		return -ENODEV;
	status = wrap_read(WACS2_DATA);
	if (!(status & BIT(22)) || status == U32_MAX)
		return -EIO;
	return ((status >> 16) & 7) ? -EBUSY : 0;
}

/* poll_timeout допускает последнее чтение за пределом интервала.
 * Для диагностики такой ответ уже недействителен. Поздний ACK не выдаём. */
static int wacs_wait_fresh(u32 want, u32 *word, ktime_t end)
{
	int ret = wait_state(want, word);

	if (ret || ktime_compare(ktime_get(), end) >= 0)
		return -ETIMEDOUT;
	return (*word & BIT(22)) && *word != U32_MAX ? 0 : -EIO;
}

static int wacs_fetch(u16 reg, u32 *word)
{
	u32 reply, idle;
	ktime_t end;
	int ret = wacs_ready();

	if (ret)
		return ret;
	/* Только запрос чтения с нулевым битом 31 и подтверждение
	 * собственного ответа. Регистры PMIC при этом не меняются. */
	end = ktime_add_us(ktime_get(), 5000);
	wrap_write((u32)(reg >> 1) << 16, WACS2_CMD);
	ret = wacs_wait_fresh(6, &reply, end);
	if (!ret) {
		wrap_write(1, WACS2_ACK);
		ret = wacs_wait_fresh(0, &idle, end);
	}
	if (ret) {
		wacs_uncertain = true;
		return ret;
	}
	*word = reply & 0xffff;
	return 0;
}

static bool wacs_holds(struct miel_view *v)
{
	return READ_ONCE(wacs_task) == current && v == wacs_client;
}

static int wacs_valid(struct miel_view *v)
{
	return wacs_holds(v) ? wacs_ready() : -EACCES;
}

static int wacs_view_read(struct miel_view *v, u16 reg, u32 *word)
{
	if (!word || !wacs_holds(v))
		return -EACCES;
	switch (reg) {
	case MT6358_LDO_VCN18_CON0:
	case 0x1c5a:
	case 0x1c60:
	case MT6358_LDO_VCN18_CON1:
	case MT6358_VCN18_ANA_CON0:
	case 0x0788:
		return wacs_fetch(reg, word);
	default:
		return -EPERM;
	}
}

static void wacs_end(struct miel_view *v)
{
	if (!wacs_holds(v))
		return;
	WRITE_ONCE(wacs_task, NULL);
	wacs_client = NULL;
	mutex_unlock(&wacs_lock);
}

int miel_pwrap_view_begin(struct miel_view *v)
{
	u32 test, id;
	int ret;

	if (!v)
		return -EINVAL;
	if (!mutex_trylock(&wacs_lock))
		return -EBUSY;
	/* Те же условия, что и в check_pmic_locked. Два контрольных
	 * чтения перед первым словом снимка подтверждают тип PMIC. */
	ret = wacs_fetch(0x040e, &test);
	if (!ret)
		ret = wacs_fetch(MT6358_SWCID, &id);
	if (!ret && (test != 0x5aa5 || id != 0x6610))
		ret = -ENODEV;
	if (ret) {
		mutex_unlock(&wacs_lock);
		return ret;
	}
	*v = (struct miel_view) { wacs_valid, wacs_view_read, wacs_end };
	wacs_client = v;
	WRITE_ONCE(wacs_task, current);
	return 0;
}
#endif
