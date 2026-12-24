// SPDX-License-Identifier: GPL-2.0-only
#include <ack409.h>
#include <poll409.inc>

/* Отдельно от ответов DOWNLOAD_CONFIG. Буфер соответствует одному
 * дескриптору RX1, без усечения события до минимального размера. */
static u32 miel_start_ack409(struct ADAPTER *ad, u8 seq)
{
	struct mt66xx_chip_info *chip = ad->chip_info;
	u32 capacity = HIF_RX_COALESCING_BUFFER_SIZE;
	u32 returned = 0, status, actual;
	u8 *buf;

	if (chip->init_evt_rxd_size != 20 ||
	    chip->init_event_size != sizeof(struct INIT_WIFI_EVENT)) {
		miel_probe409("startlen", -EINVAL, chip->init_evt_rxd_size);
		return WLAN_STATUS_FAILURE;
	}
	if (kalIsCardRemoved(ad->prGlueInfo) || fgIsBusAccessFailed) {
		miel_probe409("startbus", -EIO, seq);
		return WLAN_STATUS_FAILURE;
	}
	buf = kalMemAlloc(capacity, PHY_MEM_TYPE);
	if (!buf) {
		miel_probe409("startalloc", -ENOMEM, capacity);
		return WLAN_STATUS_FAILURE;
	}
	kalMemZero(buf, capacity);
	miel_probe409("startwait", 0, seq);
	miel_begin_rx409(buf);
	status = nicRxWaitResponse(ad, IMG_DL_STATUS_PORT_IDX, buf, capacity, &returned);
	actual = miel_end_rx409();
	if (status != WLAN_STATUS_SUCCESS) {
		miel_probe409("startrx", -EIO, status);
	} else if (actual > returned || returned > capacity) {
		miel_probe409("startlen", -EMSGSIZE, actual);
		status = WLAN_STATUS_FAILURE;
	} else if (miel_ack409(buf, actual, seq)) {
		status = WLAN_STATUS_FAILURE;
	}
	kalMemFree(buf, PHY_MEM_TYPE, capacity);
	return status;
}
