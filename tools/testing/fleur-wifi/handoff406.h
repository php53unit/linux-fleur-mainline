// SPDX-License-Identifier: GPL-2.0-only
/* Контракт временной передачи работающего CONNSYS. Вызов выполняется
 * внутри сеанса EMI. Успех означает завершённый цикл WLAN с остановкой DMA. */
struct handoff406 {
	void *ctx;
	int (*check)(void *ctx);
	int (*start)(void *ctx);
	int (*stop)(void *ctx);
};

static int handoff406_run(const struct handoff406 *h)
{
	int ret;

	if (!h || !h->check || !h->start || !h->stop)
		return -EINVAL;
	ret = h->check(h->ctx);
	if (ret)
		return ret;
	ret = h->start(h->ctx);
	/* Даже отказ запуска может оставить активный DMA. */
	if (h->stop(h->ctx))
		return -EUCLEAN;
	return ret;
}
