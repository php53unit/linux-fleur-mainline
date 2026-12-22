// SPDX-License-Identifier: GPL-2.0
#ifndef MIEL_MD1_CCIF_H
#define MIEL_MD1_CCIF_H

#include <linux/errno.h>
#include <linux/types.h>

enum md1_step {
	MD1_PREPARE_CCIF, MD1_ENABLE_VMD1, MD1_ENABLE_SRCLK,
	MD1_ENABLE_DOMAIN, MD1_RELEASE_BOOT, MD1_ENABLE_IRQ, MD1_STEP_COUNT
};

enum md1_event {
	MD1_HS1, MD1_HS2, MD1_EXCEPTION
};

struct md1_ccif_ops {
	int (*start_step)(void *ctx, enum md1_step step);
	int (*stop_step)(void *ctx, enum md1_step step);
	/* Транспорт проверяет управляющий канал и формат пакета. */
	int (*receive_event)(void *ctx, enum md1_event *event, unsigned int timeout_ms);
	int (*send_runtime)(void *ctx);
	int (*confirm_stopped)(void *ctx);
};

struct md1_ccif {
	const struct md1_ccif_ops *ops;
	void *ctx;
	unsigned int steps;
	int rollback_error;
	bool boot_stop_requested;
};

static inline int md1_ccif_stop(struct md1_ccif *session)
{
	int ret;

	/* При ошибке оставляем владение ресурсами для повторного отката. */
	while (session->steps) {
		if (session->steps == MD1_RELEASE_BOOT + 1) {
			ret = 0;
			if (!session->boot_stop_requested) {
				ret = session->ops->stop_step(session->ctx, MD1_RELEASE_BOOT);
				if (!ret)
					session->boot_stop_requested = true;
			}
			if (!ret)
				ret = session->ops->confirm_stopped(session->ctx);
		} else {
			ret = session->ops->stop_step(session->ctx, session->steps - 1);
		}
		if (ret) {
			session->rollback_error = ret;
			return ret;
		}
		session->steps--;
	}
	session->rollback_error = 0;
	session->boot_stop_requested = false;
	return 0;
}

static inline int md1_ccif_start(struct md1_ccif *session, unsigned int timeout_ms)
{
	enum md1_event event;
	int ret;

	if (session->steps)
		return -EBUSY;
	if (!timeout_ms)
		return -EINVAL;

	/* Откат каждой операции должен допускать частично выполненный шаг. */
	while (session->steps < MD1_STEP_COUNT) {
		ret = session->ops->start_step(session->ctx, session->steps++);
		if (ret)
			goto rollback;
	}

	ret = session->ops->receive_event(session->ctx, &event, timeout_ms);
	if (ret)
		goto rollback;
	if (event != MD1_HS1) {
		ret = event == MD1_EXCEPTION ? -EIO : -EPROTO;
		goto rollback;
	}

	ret = session->ops->send_runtime(session->ctx);
	if (ret)
		goto rollback;
	ret = session->ops->receive_event(session->ctx, &event, timeout_ms);
	if (ret)
		goto rollback;
	if (event == MD1_HS2)
		return 0;
	ret = event == MD1_EXCEPTION ? -EIO : -EPROTO;

rollback:
	md1_ccif_stop(session);
	return ret;
}

#endif
