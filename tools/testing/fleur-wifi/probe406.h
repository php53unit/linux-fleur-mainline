// SPDX-License-Identifier: GPL-2.0-only
#include <linux/completion.h>
#include <linux/errno.h>
#include <linux/workqueue.h>

/* Вызывать внутри сеанса владельца. commit передаёт ресурсы действующему
 * драйверу. rollback подтверждает остановку DMA и возврат оборудования.
 * При отказе rollback вызывающий обязан заблокировать повторный запуск. */
struct probe406 {
	struct work_struct work;
	struct completion done;
	int (*probe)(struct probe406 *);
	int (*commit)(struct probe406 *);
	int (*rollback)(struct probe406 *);
	int result;
	bool blocked;
};

static void probe406_worker(struct work_struct *work)
{
	struct probe406 *p = container_of(work, struct probe406, work);

	p->result = p->probe(p);
	complete(&p->done);
}

/* Объект принадлежит одному сеансу. После возврата worker завершён. */
static int probe406_run(struct probe406 *p, unsigned long timeout)
{
	int ret;

	if (!p || !p->probe || !p->commit || !p->rollback || !timeout)
		return -EINVAL;
	if (p->blocked)
		return -EUCLEAN;
	init_completion(&p->done);
	INIT_WORK(&p->work, probe406_worker);
	if (!schedule_work(&p->work))
		return -EBUSY;
	if (!wait_for_completion_timeout(&p->done, timeout)) {
		/* Тайм-аут запрещает передачу владения. Перед откатом
		 * ждём окончания worker, если он уже вошёл в probe. */
		cancel_work_sync(&p->work);
		ret = -ETIMEDOUT;
	} else {
		flush_work(&p->work);
		ret = p->result;
		if (!ret)
			ret = p->commit(p);
	}
	if (ret && p->rollback(p)) {
		p->blocked = true;
		return -EUCLEAN;
	}
	return ret;
}
