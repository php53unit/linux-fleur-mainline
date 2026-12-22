/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_ACK409_H
#define MIEL_ACK409_H
/* Для N9 на SOC2_1X1 заголовок RXD занимает 20 байт. Проверяем фактическую
 * длину DMA до обращения к событию. После результата может быть дополнение. */
static inline int miel_ack409(const u8 *buf, u32 len, u8 expected)
{
	const struct INIT_WIFI_EVENT *evt;
	const struct INIT_EVENT_CMD_RESULT *res;
	u32 detail;

	if (len < 20 + sizeof(*evt) + sizeof(*res) || len > HIF_RX_COALESCING_BUFFER_SIZE) {
		miel_probe409("startlen", -EMSGSIZE, len);
		return -EMSGSIZE;
	}
	evt = (const struct INIT_WIFI_EVENT *)(buf + 20);
	detail = ((u32)expected << 24) | ((u32)evt->ucEID << 16) |
		 ((u32)evt->ucSeqNum << 8);
	if (evt->ucEID != INIT_EVENT_ID_CMD_RESULT) {
		miel_probe409("starteid", -EPROTO, detail);
		return -EPROTO;
	}
	if (evt->ucSeqNum != expected) {
		miel_probe409("startseq", -ESTALE, detail);
		return -ESTALE;
	}
	res = (const struct INIT_EVENT_CMD_RESULT *)evt->aucBuffer;
	if (res->ucStatus) {
		miel_probe409("startstatus", -EREMOTEIO, detail | res->ucStatus);
		return -EREMOTEIO;
	}
	return 0;
}
#endif
