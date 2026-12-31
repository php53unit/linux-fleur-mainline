/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __SOC_MEDIATEK_MT6781_MMSYS_H
#define __SOC_MEDIATEK_MT6781_MMSYS_H

/* Маршрут основного дисплея из штатного драйвера MT6781. */
static const struct mtk_mmsys_routes mmsys_mt6781_routing_table[] = {
	MMSYS_ROUTE(OVL_2L, 0, OVL, 0, 0xf04, BIT(3), BIT(3)),
	MMSYS_ROUTE(OVL, 0, RDMA, 0, 0xf04, BIT(0), BIT(0)),
	MMSYS_ROUTE(OVL, 0, RDMA, 0, 0xf18, BIT(0), BIT(0)),
	MMSYS_ROUTE(OVL, 0, RDMA, 0, 0xf28, 0x3, 0),
	MMSYS_ROUTE(RDMA, 0, COLOR, 0, 0xf0c, 0x3, 1),
	MMSYS_ROUTE(DITHER, 0, DSC, 0, 0xf20, BIT(2), BIT(2)),
	MMSYS_ROUTE(DSC, 0, DSI, 0, 0xf38, BIT(1), BIT(1)),
	MMSYS_ROUTE(DSC, 0, DSI, 0, 0xf30, 0x3, 2),
};

#endif
