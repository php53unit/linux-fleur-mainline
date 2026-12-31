/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_PROBE409_H
#define MIEL_PROBE409_H
/* Отмечаем только синхронный путь запуска. rc — ошибка Linux, detail —
 * статус WLAN или уточнение этапа. Первый отказ сохраняется при откате. */
void miel_probe409(const char *stage, int rc, u32 detail);
void miel_start_timeout409(struct ADAPTER *ad, u32 dbg);
void miel_begin_rx409(u8 *buf);
bool miel_in_probe409(void);
bool miel_wait_rx409(const u8 *buf);
void miel_copied409(u32 length);
u32 miel_end_rx409(void);
#endif
