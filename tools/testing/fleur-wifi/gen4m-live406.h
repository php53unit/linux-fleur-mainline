// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_GEN4M_LIVE406_H
#define MIEL_GEN4M_LIVE406_H

/* Владелец удерживает EMI и подтверждённое питание на весь вызов.
 * check проверяет текущий сеанс, use работает с зарегистрированным WLAN,
 * quiesce прекращает новые запросы и останавливает DMA, а stopped
 * проверяет этот результат до освобождения памяти Gen4m.
 * При -EUCLEAN владелец сохраняет резервы и не снимает питание вслепую. */
struct axi_capture406;

struct miel_gen4m_live406 {
	void *ctx;
	int (*check)(void *ctx);
	int (*use)(void *ctx);
	int (*quiesce)(void *ctx);
	int (*stopped)(void *ctx);
	struct axi_capture406 *axi_debug;
};

int miel_gen4m_live406(const struct miel_gen4m_live406 *owner);
#endif
