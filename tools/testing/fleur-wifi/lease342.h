/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_LEASE342_H
#define MIEL_LEASE342_H
#include "miel-wmt-memory.h"

/* Синхронный сеанс в контексте задачи. Оба пула передаются вместе.
 * Снимок действует только внутри callback. Нельзя оставлять операции
 * после возврата. Код callback возвращается вызывающему без изменений.
 * Повторный и конкурентный вход получают -EBUSY без ожидания. */
typedef int (*miel_wmt_session_fn)(const struct miel_wmt_regions *, void *);
int miel_wmt_memory_session(miel_wmt_session_fn fn, void *arg);
#endif
