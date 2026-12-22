/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef __SOC_MEDIATEK_MT6781_MMSYS_H
#define __SOC_MEDIATEK_MT6781_MMSYS_H

/* Маршрут основного дисплея из штатного драйвера MT6781. */
static const struct mtk_mmsys_routes mmsys_mt6781_routing_table[] = {
	MMSYS_ROUTE(OVL_2L0, OVL0, 0xf04, BIT(3), BIT(3)),
	MMSYS_ROUTE(OVL0, RDMA0, 0xf04, BIT(0), BIT(0)),
	MMSYS_ROUTE(OVL0, RDMA0, 0xf18, BIT(0), BIT(0)),
	MMSYS_ROUTE(OVL0, RDMA0, 0xf28, 0x3, 0),
	MMSYS_ROUTE(RDMA0, COLOR0, 0xf0c, 0x3, 1),
	MMSYS_ROUTE(DITHER0, DSC0, 0xf20, BIT(2), BIT(2)),
	MMSYS_ROUTE(DSC0, DSI0, 0xf38, BIT(1), BIT(1)),
	MMSYS_ROUTE(DSC0, DSI0, 0xf30, 0x3, 2),
};

#endif
