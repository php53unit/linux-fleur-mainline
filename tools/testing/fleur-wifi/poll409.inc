// SPDX-License-Identifier: GPL-2.0-only
#include <ring409.h>
#include <linux/delay.h>

static int miel_before_start409(struct ADAPTER *ad)
{
	struct GLUE_INFO *gl = ad->prGlueInfo;
	struct RTMP_TX_RING *tx = &gl->rHifInfo.TxRing[TX_RING_FWDL_IDX_3];
	unsigned long end = jiffies + msecs_to_jiffies(250);
	u32 cpu = ~0U, dma = ~0U;
	int ret;

	if (ad->chip_info->u2TxInitCmdPort != TX_RING_FWDL_IDX_3 ||
	    ad->chip_info->u2TxFwDlPort != TX_RING_FWDL_IDX_3 ||
	    !tx->hw_cidx_addr || !tx->hw_didx_addr)
		return -EINVAL;
	do {
		if (fgIsBusAccessFailed || wlanIsChipNoAck(ad) ||
		    !kalDevRegRead(gl, tx->hw_cidx_addr, &cpu) ||
		    !kalDevRegRead(gl, tx->hw_didx_addr, &dma))
			return -EIO;
		ret = miel_tx409(tx->TxCpuIdx, cpu, dma);
		if (ret != -EAGAIN)
			break;
		usleep_range(100, 200);
	} while (time_before(jiffies, end));
	if (ret == -EAGAIN)
		ret = -ETIMEDOUT;
	if (ret)
		miel_probe409("txpending", ret, (cpu << 16) | (dma & 0xffff));
	return ret;
}

/* Снимок после последнего опроса. Читаем только индексы активных колец
 * и штатный SW_SYNC0. Ошибка чтения сохраняет вариант с DBGCR01. */
void miel_start_timeout409(struct ADAPTER *ad, u32 dbg)
{
	struct GLUE_INFO *gl = ad->prGlueInfo;
	struct RTMP_TX_RING *tx = &gl->rHifInfo.TxRing[TX_RING_FWDL_IDX_3];
	struct RTMP_RX_RING *rx = &gl->rHifInfo.RxRing[HIF_IMG_DL_STATUS_PORT_IDX];
	u32 tc = ~0U, td = ~0U, rc = ~0U, rd = ~0U, sync = ~0U, value;

	if (!fgIsBusAccessFailed && !wlanIsChipNoAck(ad) &&
	    kalDevRegRead(gl, tx->hw_cidx_addr, &tc) &&
	    kalDevRegRead(gl, tx->hw_didx_addr, &td) &&
	    kalDevRegRead(gl, rx->hw_cidx_addr, &rc) &&
	    kalDevRegRead(gl, rx->hw_didx_addr, &rd) &&
	    kalDevRegRead(gl, ad->chip_info->sw_sync0, &sync) && sync != ~0U &&
	    !miel_indices409(tc, td, rc, rd, sync, &value))
		miel_probe409("startpoll", -ETIMEDOUT, value);
	else
		miel_probe409("startwait", -ETIMEDOUT, dbg);
}
