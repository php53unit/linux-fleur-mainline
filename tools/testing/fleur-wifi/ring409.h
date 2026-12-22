/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_RING409_H
#define MIEL_RING409_H
/* Формат относится к SOC2_1X1. Индексы других колец не обрезаем. */
static inline int miel_indices409(u32 tc, u32 td, u32 rc, u32 rd, u32 sync, u32 *value)
{
	if (tc >= 512 || td >= 512 || rc >= 16 || rd >= 16)
		return -ERANGE;
	*value = (tc << 23) | (td << 14) | (rc << 10) | (rd << 6) | (sync & 63);
	return 0;
}

/* TX3 несёт и последнюю секцию, и команду запуска. Совпадение индексов
 * относится только к этому кольцу и не разрешает освобождать DMA. */
static inline int miel_tx409(u32 sw, u32 cpu, u32 dma)
{
	if (cpu >= 512 || dma >= 512 || sw != cpu)
		return -EIO;
	return cpu == dma ? 0 : -EAGAIN;
}
#endif
