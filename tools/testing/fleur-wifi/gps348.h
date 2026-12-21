/* SPDX-License-Identifier: GPL-2.0-only */
#include "gps-api343.h"

/* Владелец обязан исключить запросы WMT и ioctl до END.
 * Контракт операций, масок и поколения совпадает с gps-api343.h. */
int miel_gps_owner_v348(enum gps_op343 op, struct gps_sample343 *sample);
