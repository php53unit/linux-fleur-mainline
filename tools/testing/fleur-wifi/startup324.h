// SPDX-License-Identifier: GPL-2.0-only
/* Только модель. Захват до очистки EMI, освобождение после ответа worker. */
#include <linux/workqueue.h>
#include <linux/spinlock.h>

enum phase324 { OPEN324, CLEAR324, POWER324, FUNC324, QUEUED324, PROBE324, STOP324 };
enum path324 { GPS324, L5324, IOCTL324, PATHS324 };

struct gate324 {
	spinlock_t lock;
	enum phase324 phase;
	unsigned int pending, active;
	bool idle_known;
};

static int reserve324(struct gate324 *g)
{
	int ret = -EBUSY;

	spin_lock(&g->lock);
	if (g->phase == OPEN324 && g->idle_known && !g->pending && !g->active) {
		g->phase = CLEAR324;
		ret = 0;
	}
	spin_unlock(&g->lock);
	return ret;
}

static int request324(struct gate324 *g, enum path324 path, bool wmt_only)
{
	int ret = -EBUSY;

	spin_lock(&g->lock);
	/* Отрицательный контроль: отдельный ioctl не проходит через WMT. */
	if (g->phase == OPEN324 || (wmt_only && path == IOCTL324)) {
		g->pending |= BIT(path);
		ret = 0;
	}
	spin_unlock(&g->lock);
	return ret;
}

struct race324 {
	struct work_struct work;
	struct gate324 gate;
	unsigned int denied;
};

static void compete324(struct work_struct *work)
{
	struct race324 *r = container_of(work, struct race324, work);
	unsigned int path;

	for (path = 0; path < PATHS324; path++)
		if (request324(&r->gate, path, false) == -EBUSY)
			r->denied++;
}

static int finish324(struct gate324 *g, bool success)
{
	int ret = -ESTALE;

	spin_lock(&g->lock);
	if (g->phase == PROBE324 || (g->phase == QUEUED324 && !success)) {
		g->phase = success ? OPEN324 : STOP324;
		ret = 0;
	}
	spin_unlock(&g->lock);
	return ret;
}

static int check324(void)
{
	struct race324 r = {};
	struct gate324 *g = &r.gate;
	unsigned int path, phase;

	spin_lock_init(&g->lock);
	INIT_WORK(&r.work, compete324);
	if (reserve324(g) != -EBUSY)
		return -EINVAL;
	g->idle_known = true;
	for (path = 0; path < PATHS324; path++) {
		if (request324(g, path, false) || reserve324(g) != -EBUSY)
			return -EINVAL;
		g->active = g->pending;
		g->pending = 0;
		if (reserve324(g) != -EBUSY)
			return -EINVAL;
		g->active = 0;
	}
	if (reserve324(g) || request324(g, IOCTL324, true))
		return -EINVAL;
	g->pending = 0;
	for (phase = CLEAR324; phase <= PROBE324; phase++) {
		/* Фиксируем точку конкуренции, не удерживая spinlock при ожидании. */
		g->phase = phase;
		if (!schedule_work(&r.work))
			return -EINVAL;
		flush_work(&r.work);
		if (g->pending || r.denied != 3 * phase)
			return -EINVAL;
		if (phase == QUEUED324 && finish324(g, true) != -ESTALE)
			return -EINVAL;
	}
	if (finish324(g, true) || request324(g, GPS324, false))
		return -EINVAL;
	g->pending = 0;
	if (reserve324(g))
		return -EINVAL;
	g->phase = QUEUED324;
	if (finish324(g, false) || finish324(g, true) != -ESTALE ||
	    request324(g, L5324, false) != -EBUSY || reserve324(g) != -EBUSY)
		return -EINVAL;
	pr_info("MIEL19 V324 existing=6 unknown=1 blocked=15 timeout=closed legacy=1\n");
	return 0;
}
