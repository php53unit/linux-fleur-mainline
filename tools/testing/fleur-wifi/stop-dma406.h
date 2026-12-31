// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_STOP_DMA406_H
#define MIEL_STOP_DMA406_H

#include <linux/bits.h>
#include <linux/errno.h>
#include <linux/limits.h>
#include <linux/types.h>

#define MIEL_WFDMA_CFG406 0x4208
#define MIEL_WFDMA_EN406 (BIT(0) | BIT(2))
#define MIEL_WFDMA_BUSY406 (BIT(1) | BIT(3))

/* Вызывается после запрета новой работы и синхронизации IRQ.
 * Биты WFDMA проверяют только движок. Завершение AXI проверяется отдельно. */
struct stop_dma406 {
	void *ctx;
	int (*read)(void *, u32, u32 *);
	int (*write)(void *, u32, u32);
	void (*delay)(void *);
};

static inline int stop_dma406_run(const struct stop_dma406 *io)
{
	unsigned int i;
	u32 cfg;
	int ret;

	ret = io->read(io->ctx, MIEL_WFDMA_CFG406, &cfg);
	if (ret || cfg == U32_MAX)
		return ret ?: -EIO;
	if (cfg & MIEL_WFDMA_EN406) {
		/* Сохраняем настройки остальных полей GLO_CFG. */
		ret = io->write(io->ctx, MIEL_WFDMA_CFG406, cfg & ~MIEL_WFDMA_EN406);
		if (ret)
			return ret;
	}
	for (i = 0; i < 100; i++) {
		ret = io->read(io->ctx, MIEL_WFDMA_CFG406, &cfg);
		if (ret || cfg == U32_MAX)
			return ret ?: -EIO;
		if (cfg & MIEL_WFDMA_EN406)
			return -EAGAIN;
		if (!(cfg & MIEL_WFDMA_BUSY406))
			return 0;
		io->delay(io->ctx);
	}
	return -ETIMEDOUT;
}
#endif
