// SPDX-License-Identifier: GPL-2.0-only
/* Модель границы Gen4m. Очереди, ожидание и таймеры настоящего ядра,
 * роль устройства играет счётчик отправок. Только для QEMU virt. */
#include <linux/module.h>
#include <linux/of.h>
#include <linux/slab.h>
#include <linux/workqueue.h>

#define GLUE_FLAG_HIF_PROCESS (BIT(0) | BIT(1))
#define ACPI_STATE_D0 0
#define TX_RING_CMD_IDX_2 2
#define TRUE true
#define IN
#define ASSERT(x) WARN_ON(!(x))
#define DBGLOG(...) do { } while (0)
#define CHECK(x) do { if (!(x)) { pr_err("GEN4M_FAIL %d\n", __LINE__); return -EINVAL; } } while (0)

struct ADAPTER {
	int rAcpiState;
	struct { unsigned int u4NumElem; } rPendingCmdQueue;
};
struct GL_HIF_INFO {
	bool fgIsPowerOff;
	struct { unsigned int u4UsedCnt; } rTokenInfo, TxRing[3];
	struct list_head rTxCmdQ;
};
struct GLUE_INFO {
	struct ADAPTER *prAdapter;
	struct GL_HIF_INFO rHifInfo;
	wait_queue_head_t waitq_hif;
	unsigned long ulFlag;
	bool fgIsInSuspendMode;
};

static struct ADAPTER adapter;
static struct GLUE_INFO glue = { .prAdapter = &adapter };
static bool fgIsBusAccessFailed, resetting, stopped, noack;
#define kalIsResetting() resetting
#define nicSerIsTxStop(ad) stopped
#define wlanIsChipNoAck(ad) noack

#include "wait.inc"

enum ENUM_CMD_TX_RESULT { CMD_TX_RESULT_SUCCESS, CMD_TX_RESULT_FAILED, CMD_TX_RESULT_QUEUED };
enum { COMMAND_TYPE_GENERAL_IOCTL, COMMAND_TYPE_NETWORK_IOCTL, OTHER_CMD };
struct CMD_INFO {
	void (*pfHifTxCmdDoneCb)(struct ADAPTER *, struct CMD_INFO *);
	void (*pfCmdTimeoutHandler)(struct ADAPTER *, struct CMD_INFO *);
	bool fgSetQuery, fgNeedResp;
	int eCmdType;
};
struct TX_CMD_REQ {
	struct list_head list;
	struct CMD_INFO *prCmdInfo;
	u8 ucTC;
};

static unsigned int writes, freed, pages, released, timeout_calls, done;
static bool oom, reject;
#define kalMemAlloc(n, type) (oom ? NULL : kmalloc(n, GFP_KERNEL))
#define cmdBufFreeCmdInfo(ad, cmd) do { freed++; } while (0)
#define nicTxReleaseResource_PSE(ad, type, count, flag) do { pages++; } while (0)
#define wlanReleaseCommand(ad, cmd, reason) do { released++; } while (0)

static void timed_out(struct ADAPTER *ad, struct CMD_INFO *cmd)
{
	timeout_calls++;
}

static void queued(struct ADAPTER *ad, struct CMD_INFO *cmd)
{
	done++;
}

static enum ENUM_CMD_TX_RESULT halWpdmaWriteCmd(struct GLUE_INFO *g, struct CMD_INFO *cmd, u8 tc)
{
	writes++;
	return reject ? CMD_TX_RESULT_FAILED : CMD_TX_RESULT_SUCCESS;
}

static enum ENUM_CMD_TX_RESULT kalDevWriteCmdByQueue(struct GLUE_INFO *, struct CMD_INFO *, u8);
enum ENUM_CMD_TX_RESULT kalDevWriteCmd(struct GLUE_INFO *, struct CMD_INFO *, u8);
bool kalDevKickCmd(struct GLUE_INFO *);
#include "cmd.inc"

static void interrupt(struct work_struct *work)
{
	set_bit(1, &glue.ulFlag);
	wake_up_interruptible(&glue.waitq_hif);
}

static int test_wait(void)
{
	struct GL_HIF_INFO *hif = &glue.rHifInfo;
	unsigned int tries = 0, i;
	bool poll;

	init_waitqueue_head(&glue.waitq_hif);
	CHECK(!miel_hif_pending(&glue));
	hif->TxRing[2].u4UsedCnt = 1;
	CHECK(miel_hif_pending(&glue));
	hif->TxRing[2].u4UsedCnt = 0;
	hif->rTokenInfo.u4UsedCnt = 1;
	CHECK(miel_hif_pending(&glue));
	hif->rTokenInfo.u4UsedCnt = 0;
	adapter.rPendingCmdQueue.u4NumElem = 1;
#define BLOCKED(field) do { field = 1; CHECK(!miel_hif_pending(&glue)); field = 0; } while (0)
	BLOCKED(glue.fgIsInSuspendMode);
	BLOCKED(hif->fgIsPowerOff);
	BLOCKED(adapter.rAcpiState);
	BLOCKED(fgIsBusAccessFailed);
	BLOCKED(resetting);
	BLOCKED(stopped);
	BLOCKED(noack);
	for (i = 0; i < 3; ++i) {
		unsigned long start = jiffies;

		CHECK(miel_hif_wait(&glue, &tries) && tries == i + 1);
		CHECK(time_after_eq(jiffies, start + msecs_to_jiffies(250)));
		CHECK(!glue.ulFlag && !writes);
	}
	/* После третьей проверки ждём IRQ, без четвёртой проверки по таймеру.
	 * Затем IRQ в пределах первого интервала и обычный простой. */
	for (i = 0; i < 3; ++i) {
		struct delayed_work irq;

		INIT_DELAYED_WORK_ONSTACK(&irq, interrupt);

		if (i == 1)
			tries = 0;
		if (i == 2) {
			tries = 3;
			adapter.rPendingCmdQueue.u4NumElem = 0;
		}
		schedule_delayed_work(&irq, msecs_to_jiffies(i == 1 ? 20 : 400));
		poll = miel_hif_wait(&glue, &tries);
		cancel_delayed_work_sync(&irq);
		destroy_delayed_work_on_stack(&irq);
		CHECK(!poll && glue.ulFlag == BIT(1) && tries == (i ? 0 : 3));
		glue.ulFlag = 0;
	}
	/* После успешной обработки статуса новый запрос получает свой бюджет. */
	adapter.rPendingCmdQueue.u4NumElem = 1;
	glue.ulFlag = BIT(0);
	CHECK(!miel_hif_wait(&glue, &tries) && tries == 0);
	glue.ulFlag = 0;
	CHECK(miel_hif_wait(&glue, &tries) && tries == 1 && !writes);
	adapter.rPendingCmdQueue.u4NumElem = 0;
	CHECK(!miel_hif_pending(&glue));
	pr_info("GEN4M_WAIT_OK limits=3 blockers=7 irq=1 idle=1 halt=1 rearm=1\n");
	return 0;
}

static int test_cmd(void)
{
	struct CMD_INFO cmd = { .pfHifTxCmdDoneCb = queued };
	int i;

	INIT_LIST_HEAD(&glue.rHifInfo.rTxCmdQ);
	CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_SUCCESS);
	CHECK(writes == 1 && !freed && !pages);
	reject = true;
	for (i = 0; i < 512; ++i)
		CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_FAILED);
	CHECK(writes == 513 && freed == 512 && released == 512 && pages == 512);
	cmd.pfCmdTimeoutHandler = timed_out;
	cmd.eCmdType = COMMAND_TYPE_NETWORK_IOCTL;
	cmd.fgSetQuery = cmd.fgNeedResp = true;
	stopped = oom = true;
	CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_FAILED);
	CHECK(writes == 513 && freed == 513 && timeout_calls == 1);
	oom = false;
	for (i = 0; i < 2; ++i) {
		CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_QUEUED);
		CHECK(writes == 513 + i && freed == 513 + i);
		CHECK(kalDevKickCmd(&glue) && list_empty(&glue.rHifInfo.rTxCmdQ));
		reject = false;
	}
	CHECK(writes == 515 && done == 1 && freed == 514 && timeout_calls == 2);
	stopped = false;
	reject = true;
	cmd.fgNeedResp = false;
	CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_FAILED);
	cmd.fgNeedResp = true;
	cmd.eCmdType = OTHER_CMD;
	CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_FAILED);
	cmd.eCmdType = COMMAND_TYPE_GENERAL_IOCTL;
	cmd.pfHifTxCmdDoneCb = NULL;
	CHECK(kalDevWriteCmd(&glue, &cmd, 4) == CMD_TX_RESULT_FAILED);
	CHECK(writes == 518 && freed == 514 && pages == 514 && released == 512 && timeout_calls == 2);
	pr_info("GEN4M_CMD_OK released=514 retries=0\n");
	return 0;
}

static int __init run(void)
{
	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	return test_wait() ?: test_cmd();
}
module_init(run);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur Gen4m wait and command tests for QEMU");
