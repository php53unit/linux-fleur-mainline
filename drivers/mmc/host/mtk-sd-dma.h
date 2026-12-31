/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MTK_SD_MIEL_DMA_H
#define MTK_SD_MIEL_DMA_H

#include <linux/mmc/host.h>
#include <linux/sizes.h>
#include "mmc_hsq.h"

/* У Miel при DMA выше 4 ГиБ нужен SWIOTLB. Весь запрос ограничен
 * проверенными 128 КиБ, чтобы слияние страниц не обошло предел сегмента. */
static inline int msdc_miel_dma_limits(struct mmc_host *mmc, size_t mapping)
{
	size_t limit = min_t(size_t, mapping, SZ_128K);

	limit = round_down(limit, 512);
	if (limit < PAGE_SIZE)
		return -EINVAL;
	mmc->max_seg_size = min_t(unsigned int, mmc->max_seg_size, limit);
	mmc->max_req_size = min_t(unsigned int, mmc->max_req_size, limit);
	mmc->max_blk_count = min(mmc->max_blk_count, mmc->max_req_size / 512);
	return 0;
}

/* Команда ещё не отправлена. Если HSQ приняла запрос, освободить её
 * слот обязан тот же путь, что и при аппаратном завершении. */
static inline void msdc_miel_dma_failed(struct mmc_host *mmc,
					struct mmc_request *mrq)
{
	mrq->data->bytes_xfered = 0;
	mrq->cmd->error = -ENOSPC;
	if (!mmc_hsq_finalize_request(mmc, mrq))
		mmc_request_done(mmc, mrq);
}
#endif
