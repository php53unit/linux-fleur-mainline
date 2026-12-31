"""Добавляем диагностику в изолированную копию Gen4m после v408."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
kind = sys.argv[2]
if kind not in ("409-guest", "409-native"):
    raise ValueError(kind)


def replace(text, anchor, updated):
    if text.count(anchor) != 1:
        raise ValueError((anchor, text.count(anchor)))
    return text.replace(anchor, updated)


def edit(name, change):
    file = root / name
    data = replace(file.read_text(encoding="utf-8"), '#include "precomp.h"',
                   '#include "precomp.h"\n#include <probe409.h>')
    file.write_text(change(data), encoding="utf-8")


def axi(s):
    s = replace(s, 'static struct task_struct *caller408;',
                '#include <probe409.inc>\nstatic struct task_struct *caller408;')
    s = replace(s, '    if (miel_emi_check407())\n        return -ESTALE;',
                '''    miel_probe409("callback", 0, 0);
    if (miel_emi_check407()) {
        miel_probe409("callback", -ESTALE, 0);
        return -ESTALE;
    }
    miel_probe409("hif", 0, 0);''')
    s = replace(s, 'WRITE_ONCE(caller408, current);',
                '''WRITE_ONCE(probe_task409, current);
    miel_probe409("wmt", 0, 0);
    WRITE_ONCE(caller408, current);''')
    s = replace(s, '''        return -EUCLEAN;
    }
    return owner->use(owner->ctx) ? -EUCLEAN : 0;''',
                '''        return finish409(ret);
    }
    miel_probe409("parent", 0, 0);
    return finish409(owner->use(owner->ctx));''')
    s = replace(s, 'if (pfWlanProbe((void *) g_prPlatDev, (void *) prDriverData) !=\n'
                '\t\t\tWLAN_STATUS_SUCCESS) {',
                '''ret = pfWlanProbe((void *) g_prPlatDev, (void *) prDriverData);
	if (ret != WLAN_STATUS_SUCCESS) {
		miel_probe409(NULL, ret, 0);''')
    s = replace(s, 'ret = request_irq(prHifInfo->u4IrqId, mtk_axi_interrupt, IRQF_SHARED,',
                '''miel_probe409("irq", 0, prHifInfo->u4IrqId);
	ret = request_irq(prHifInfo->u4IrqId, mtk_axi_interrupt, IRQF_SHARED,''')
    for op, stage in [("request_irq", "irq"), ("enable_irq_wake", "wake")]:
        anchor = f'DBGLOG(INIT, INFO, "{op}(%u) ERROR(%d)\\n",\n\t\t\t\tprHifInfo->u4IrqId, ret);'
        s = replace(s, anchor, f'miel_probe409("{stage}", ret, prHifInfo->u4IrqId);\n\t\t' + anchor)
    return s


def glue(s):
    # Исходная функция теряет errno register_netdev при возврате индекса.
    anchor = "static int32_t wlanNetRegister(struct wireless_dev *prWdev)\n{"
    s = replace(s, anchor, '''static int register409(struct net_device *dev, u32 idx)
{
	int rc = register_netdev(dev);

	if (rc)
		miel_probe409("register", rc, idx);
	return rc;
}

''' + anchor)
    s = replace(s, 'register_netdev(gprWdev[u4Idx]->netdev)\n\t\t\t\t< 0',
                'register409(gprWdev[u4Idx]->netdev, u4Idx)\n\t\t\t\t< 0')
    begin = s.index("static int32_t wlanProbe(void *pvData, void *pvDriverData)\n{")
    end = s.index("/* end of wlanProbe() */", begin)
    p = s[begin:end]
    for anchor, stage in [
        ("bRet = glBusInit(pvData);", "bus"),
        ("prWdev = wlanNetCreate(pvData, pvDriverData);", "create"),
        ("i4Status = glBusSetIrq(", "irq"),
        ("wlanOnPreAdapterStart(", "adapter"),
        ("wlanOnPreNetRegister(", "prereg"),
        ("i4DevIdx = wlanNetRegister(prWdev);", "register"),
        ("i4Status = procCreateFsEntry(", "proc"),
        ("i4Status = sysCreateFsEntry(", "sys"),
        ("i4Status = kalMetInitProcfs(", "met"),
        ("eFailReason = FAIL_BY_RESET;", "reset"),
    ]:
        p = replace(p, '\t\t'+anchor, f'\t\tmiel_probe409("{stage}", 0, 0);\n\t\t'+anchor)
    p = replace(p, 'switch (eFailReason) {',
                'miel_probe409(NULL, i4Status, eFailReason);\n\t\tswitch (eFailReason) {')
    if kind == "409-guest":
        # Только в госте имитируем отказы между созданием и регистрацией.
        injection = '''if (fail409) {
            if (fail409 == 1)
                miel_probe409("irq", -EBUSY, 317);
            else if (fail409 == 2)
                miel_probe409("own", -ETIMEDOUT, (120U << 3) | 2);
            else if (fail409 == 3)
                miel_probe409("fwmap", -ENOENT, 0x101);
            else if (fail409 == 8) {
                u32 detail;

                if (miel_indices409(12, 12, 2, 3, 0, &detail))
                    return -EINVAL;
                miel_probe409("startpoll", -ETIMEDOUT, detail);
            } else if (fail409 == 9) {
                if (miel_tx409(11, 11, 10) != -EAGAIN)
                    return -EINVAL;
                miel_probe409("txpending", -ETIMEDOUT, (11U << 16) | 10);
            }
            else {
                u8 reply[36] = { [24] = 1, [25] = 7 };
                if (fail409 == 4)
                    reply[25] = 6;
                if (fail409 == 5)
                    reply[28] = 1;
                if (fail409 == 7)
                    reply[24] = 4;
                if (!miel_ack409(reply, fail409 == 6 ? 28 : sizeof(reply), 7))
                    return -EINVAL;
            }
            miel_probe409("adapter", -EIO, 0);
            return -EIO;
        }
        {
            /* Успех как для минимального события, так и с хвостом. */
            u8 reply[36] = { [24] = 1, [25] = 7 };
            if (miel_ack409(reply, 32, 7) || miel_ack409(reply, 36, 7))
                return -EINVAL;
        }
        '''
        p = replace(p, 'eth_hw_addr_random(gPrDev);', injection+'eth_hw_addr_random(gPrDev);')
        p = '#include <ack409.h>\n#include <ring409.h>\nstatic unsigned int fail409;\nmodule_param(fail409, uint, 0000);\n' + p
    return s[:begin] + p + s[end:]


def adapter(s):
    begin = s.index("uint32_t wlanAdapterStart(IN struct ADAPTER")
    end = s.index("/* wlanAdapterStart */", begin)
    p = s[begin:end]
    for anchor, stage in [
        ("u4Status = nicAllocateAdapterMemory(prAdapter);", "alloc"),
        ("ACQUIRE_POWER_CONTROL_FROM_PM(prAdapter);", "own"),
        ("u4Status = nicInitializeAdapter(prAdapter);", "nic"),
        ("if (!halHifSwInfoInit(prAdapter))", "rings"),
        ("if (wlanSetChipEcoInfo(prAdapter)", "eco"),
        ("u4Status = wlanDownloadFW(prAdapter);", "download"),
        ("u4Status = wlanCheckWifiFunc(prAdapter, TRUE);", "fwready"),
        ("u4Status = wlanQueryNicCapabilityV2(prAdapter);", "cap"),
    ]:
        p = replace(p, anchor, f'miel_probe409("{stage}", 0, 0);\n\t\t{anchor}')
    p = replace(p, 'prAdapter->u4HifDbgFlag |= DEG_HIF_DEFAULT_DUMP;',
                'miel_probe409(NULL, -EIO, u4Status);\n\t\tprAdapter->u4HifDbgFlag |= DEG_HIF_DEFAULT_DUMP;')
    return s[:begin] + p + s[end:]


def firmware(s):
    a = s.index("uint32_t wlanConfigWifiFunc(IN struct ADAPTER")
    b = s.index("uint32_t wlanRamCodeDynMemMapSendComplete(", a)
    start = s[a:b]
    start = replace(start, 'if (!prCmdInfo) {', '''if (!prCmdInfo) {
		miel_probe409("startalloc", -ENOMEM, 0);''')
    anchor = 'u4Status = WLAN_STATUS_FAILURE;'
    if start.count(anchor) != 2:
        raise ValueError("start tx")
    start = start.replace(anchor, '''miel_probe409("starttc", -ETIMEDOUT, ucTC);
				u4Status = WLAN_STATUS_FAILURE;''', 1)
    start = replace(start, '\t\t\tu4Status = WLAN_STATUS_FAILURE;\n\t\t\tDBGLOG',
                    '''			miel_probe409("starttx", -EIO, prChipInfo->u2TxInitCmdPort);
			u4Status = WLAN_STATUS_FAILURE;
			DBGLOG''')
    start = replace(start, 'u4Status = wlanConfigWifiFuncStatus(prAdapter, ucCmdSeqNum);',
                    '''u4Status = miel_in_probe409() ?
		miel_start_ack409(prAdapter, ucCmdSeqNum) :
		wlanConfigWifiFuncStatus(prAdapter, ucCmdSeqNum);''')
    s = s[:a] + '#include <start-ack409.inc>\n' + start + s[b:]
    begin = s.index("uint32_t wlanConnacFormatDownload(IN struct ADAPTER")
    end = s.index("uint32_t wlanDownloadFW(", begin)
    p = s[begin:end]
    for anchor, stage, detail in [
        ("if (prFwBuffer == NULL) {", "fwmap", "eDlIdx"),
        ("if (wlanGetConnacTailerInfo(", "tail", "u4FwSize"),
        ("if (prAdapter->chip_info->checkbushang) {", "fwbus", "0"),
        ("rDlStatus = wlanImageSectionDownloadStage(", "sections", "ucRegionNum"),
    ]:
        p = replace(p, anchor, f'miel_probe409("{stage}", 0, {detail});\n\t{anchor}')
    p = replace(p, "ram_entry = wlanDetectRamEntry(", '''if (rDlStatus != WLAN_STATUS_SUCCESS) {
		miel_probe409("sections", -EIO, rDlStatus);
		goto exit;
	}
	if (miel_in_probe409()) {
		int ret = miel_before_start409(prAdapter);

		if (ret) {
			miel_probe409("txpending", ret, 0);
			rDlStatus = WLAN_STATUS_FAILURE;
			goto exit;
		}
	}
	miel_probe409("fwstart", 0, 0);
	ram_entry = wlanDetectRamEntry(''')
    p = replace(p, 'exit:\n', '''exit:
	if (rDlStatus || rCfgStatus)
		miel_probe409(NULL, -EIO, rDlStatus ?: rCfgStatus);
''')
    return s[:begin] + p + s[end:]


def ownership(s):
    a = s.index("uint32_t halRxWaitResponse(")
    b = s.index("void halEnableInterrupt(", a)
    wait = replace(s[a:b], 'if (wlanIsChipNoAck(prAdapter)) {',
                   '''if (wlanIsChipNoAck(prAdapter)) {
			if (miel_wait_rx409(pucRspBuffer))
				miel_probe409("startnoack", -EIO, ucPortIdx);''')
    wait = replace(wait, 'if (halIsTimeout(u4Time, RX_RESPONSE_TIMEOUT)) {',
                   '''/* Холодный старт получает ещё один интервал. Команду не
		 * отправляем повторно и ждём только исходный номер. */
		if (halIsTimeout(u4Time, miel_wait_rx409(pucRspBuffer) ?
				 2 * RX_RESPONSE_TIMEOUT : RX_RESPONSE_TIMEOUT)) {''')
    wait = replace(wait, 'kalUdelay(50);', '''if (miel_wait_rx409(pucRspBuffer) &&
		    halIsTimeout(u4Time, 50))
			usleep_range(200, 400);
		else
			kalUdelay(50);''')
    wait = replace(wait, 'DBGLOG(HAL, ERROR, "CONN_HIF_ON_DBGCR01',
                   '''if (miel_wait_rx409(pucRspBuffer))
				miel_start_timeout409(prAdapter, u4Value);
			DBGLOG(HAL, ERROR, "CONN_HIF_ON_DBGCR01''')
    s = s[:a] + wait + s[b:]
    anchor = "halDriverOwnTimeout(prAdapter, u4CurrTick, fgTimeout);"
    s = replace(s, anchor, '''miel_probe409("own", fgTimeout ? -ETIMEDOUT : -EIO,
				      (i << 3) | (!!fgIsBusAccessFailed << 2) |
				      (!!fgTimeout << 1) | !!fgResult);
			''' + anchor)
    anchor = '} else if (wlanIsChipNoAck(prAdapter)) {'
    return replace(s, anchor, anchor + '\n\t\t\tmiel_probe409("noack", -EIO, i);')


def fwopen(s):
    # Один кандидат N9, проверенный каталогом. Не фиксируем неудачу
    # промежуточного имени, если открытие в конечном счёте удалось.
    a = s.index("uint32_t kalFirmwareOpen(")
    b = s.index("error_open:", a)
    p = s[a:b]
    p = replace(p, "int ret;", "int ret = -ENOENT;")
    p = replace(p, "if (!fgResult)\n\t\tgoto error_open;", '''if (!fgResult) {
		miel_probe409("fwmap", ret, ((u32)ucCurEcoVer << 8) | ucNameIdx);
		goto error_open;
	}''')
    return s[:a] + p + s[b:]


def receive(s):
    a = s.index("u_int8_t kalDevPortRead(")
    b = s.index("kalDevPortWrite(", a)
    read = replace(s[a:b], 'if (pRxD->SDLen0 > u4Len) {',
                   '''if (miel_wait_rx409(pucBuf)) {
		/* Считываем размер до сброса DMADONE и копируем только принятые
		 * байты. Пропуск пакета не должен означать успешный ответ. */
		u32 len;

		dma_rmb();
		len = pRxD->SDLen0;

		if (!len || len > u4Len || len > prRxRing->u4BufSize ||
		    len > pRxCell->DmaBuf.AllocSize || !prMemOps->copyEvent) {
			miel_probe409("startlen", -EMSGSIZE, len);
			fgRet = FALSE;
			goto skip;
		}
		u4Len = len;
	}
	if (pRxD->SDLen0 > u4Len) {''')
    anchor = 'pRxD->SDPtr0 = (uint64_t)prDmaBuf->AllocPa'
    read = replace(read, anchor, '''if (miel_wait_rx409(pucBuf))
		miel_copied409(u4Len);
	''' + anchor)
    read = replace(read, 'if (!prRxRing->fgIsDumpLog) {',
                   '''if (miel_wait_rx409(pucBuf))
			miel_probe409("rxdesc", -ETIMEDOUT, u4CpuIdx);
		if (!prRxRing->fgIsDumpLog) {''')
    read = replace(read, '/* Rx segmented packet */',
                   '''if (miel_wait_rx409(pucBuf))
			miel_probe409("rxsegment", -EPROTO, pRxD->SDLen0);
		/* Rx segmented packet */''')
    read = replace(read, 'pRxD->DMADONE = 0;', '''pRxD->DMADONE = 0;
	if (miel_in_probe409())
		dma_wmb();''')
    end = s.index('void kalDevReadIntStatus(', b)
    write = s[b:end]
    write = replace(write, 'kalDevRegRead(prGlueInfo, prTxRing->hw_cidx_addr, &prTxRing->TxCpuIdx);',
                    '''if (!kalDevRegRead(prGlueInfo, prTxRing->hw_cidx_addr, &prTxRing->TxCpuIdx) &&
	    miel_in_probe409())
		return FALSE;''')
    write = replace(write, 'pTxCell->pPacket = NULL;', '''if (miel_in_probe409() && (!pTxD || !prMemOps->copyCmd ||
	    !pTxCell->DmaBuf.AllocVa || u4Len > pTxCell->DmaBuf.AllocSize))
		return FALSE;
	pTxCell->pPacket = NULL;''')
    write = replace(write, 'kalDevRegWrite(prGlueInfo, prTxRing->hw_cidx_addr, prTxRing->TxCpuIdx);',
                    '''/* Дескриптор и данные должны стать видимы до изменения CIDX. */
	if (miel_in_probe409())
		dma_wmb();
	if (!kalDevRegWrite(prGlueInfo, prTxRing->hw_cidx_addr, prTxRing->TxCpuIdx) &&
	    miel_in_probe409())
		return FALSE;''')
    return s[:a] + read + write + s[end:]


def transmit(s):
    # На AXI HAL_WRITE_TX_PORT теряет возврат kalDevPortWrite.
    anchor = 'HAL_WRITE_TX_PORT(prAdapter, u2Port/*NIC_TX_INIT_CMD_PORT*/,'
    return replace(s, anchor, '''if (miel_in_probe409()) {
		if (prAdapter->rAcpiState == ACPI_STATE_D3 ||
		    u2Port != TX_RING_FWDL_IDX_3 || fgIsBusAccessFailed ||
		    !kalDevPortWrite(prAdapter->prGlueInfo, u2Port, u2OverallBufferLength,
				     pucOutputBuf, prAdapter->u4CoalescingBufCachedSize)) {
			miel_probe409("starttx", -EIO, ((u32)u2Port << 16) | u2OverallBufferLength);
			return WLAN_STATUS_FAILURE;
		}
		return WLAN_STATUS_SUCCESS;
	}
	''' + anchor)


edit("os/linux/hif/axi/axi.c", axi)
edit("os/linux/hif/common/kal_pdma.c", receive)
edit("nic/nic_tx.c", transmit)
edit("os/linux/hif/common/hal_pdma.c", ownership)
edit("os/linux/gl_kal.c", fwopen)
edit("os/linux/gl_init.c", glue)
edit("common/wlan_lib.c", adapter)
edit("chips/common/fw_dl.c", firmware)
