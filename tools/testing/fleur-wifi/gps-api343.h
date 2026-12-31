/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_GPS_API343_H
#define MIEL_GPS_API343_H
#include <linux/types.h>
#include <linux/bits.h>

/* Для реализации владельцем GPS. Только чтение без активации CONNSYS.
 * При успешном BEGIN владелец блокирует новые запросы WMT и ioctl до END.
 * Ошибка BEGIN не оставляет захвата. SAMPLE возвращает свежие признаки
 * для того же сеанса. END освобождает захват даже при ошибке проверки.
 * Все вызовы синхронны в одной задаче под сеансом WMT. */
enum gps_op343 { GPS_BEGIN343, GPS_SAMPLE343, GPS_END343 };
enum gps_fact343 {
	GPS_L1_OFF343 = BIT(0), GPS_L5_OFF343 = BIT(1),
	GPS_TX_IDLE343 = BIT(2), GPS_RX_IDLE343 = BIT(3),
	GPS_DRAINED343 = BIT(4), GPS_QUEUE_EMPTY343 = BIT(5),
	GPS_EXCLUSIVE343 = BIT(6), GPS_FRESH343 = BIT(7),
};
#define GPS_ALL343 GENMASK(7, 0)
struct gps_sample343 {
	u64 epoch;
	u32 known, confirmed;
};

/* BEGIN выдаёт ненулевое поколение. SAMPLE получает его на входе.
 * Неизвестные состояния нельзя отмечать в known. */
int miel_gps_guard_v343(enum gps_op343 op, struct gps_sample343 *sample);
#endif
