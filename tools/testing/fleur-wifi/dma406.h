// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_DMA406_H
#define MIEL_DMA406_H

/* Снимок формирует владелец после остановки приёма новых запросов.
 * AXI idle должен подтверждаться отдельно от флагов WFDMA. */
struct dma406_sample {
	u32 glo_cfg;
	bool valid, irq_quiet, axi_idle;
};

static int dma406_stopped(const struct dma406_sample *first,
			  const struct dma406_sample *second)
{
	const u32 dma_active = BIT(0) | BIT(1) | BIT(2) | BIT(3);

	if (!first->valid || !second->valid ||
	    first->glo_cfg == U32_MAX || second->glo_cfg == U32_MAX)
		return -ENODATA;
	if (first->glo_cfg != second->glo_cfg)
		return -EAGAIN;
	if ((first->glo_cfg & dma_active) || !first->irq_quiet ||
	    !second->irq_quiet || !first->axi_idle || !second->axi_idle)
		return -EBUSY;
	return 0;
}
#endif
