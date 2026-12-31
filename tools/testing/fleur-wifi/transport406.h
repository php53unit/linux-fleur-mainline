// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_TRANSPORT406_H
#define MIEL_TRANSPORT406_H

struct miel_transport;

/* Синхронный вызов из задачи, выполняющей операции настройки EMI.
 * Владение аппаратными ресурсами обеспечивает вызывающая сторона.
 * Транспорт должен оставаться действительным до возврата fn. */
int miel_emi_run406(struct miel_transport *transport, int (*fn)(void *), void *ctx);

#endif
