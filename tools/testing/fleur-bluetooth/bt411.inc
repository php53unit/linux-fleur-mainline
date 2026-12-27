// SPDX-License-Identifier: GPL-2.0-only
/* Единственный читатель BTIF после WMT. Весь обмен выполняет один поток.
 * При потере синхронизации питание и владение EMI сохраняются до перезагрузки. */
#include <linux/delay.h>
#include <linux/kthread.h>
#include <linux/skbuff.h>
#include <linux/crc16.h>
#include <net/bluetooth/bluetooth.h>
#include <net/bluetooth/hci_core.h>
#include <net/bluetooth/hci_h4.h>
#include "stp411.h"
#include "miel-pwrap.h"

static bool bt411_enable;
module_param(bt411_enable, bool, 0400);
static char bt411_state[40] = "disabled";
module_param_string(bt411_state, bt411_state, sizeof(bt411_state), 0400);

struct bt411 {
	struct hci_dev *hdev;
	struct task_struct *thread;
	/* Закрытие синхронизировано с разбором H:4 и отправкой. */
	struct mutex io_lock;
	struct sk_buff_head txq;
	struct sk_buff *rxskb;
	u8 rx[STP411_MAX + 2], tx[STP411_MAX + 6];
	u8 txseq, rxseq, lastack, pending, alignment, padding;
	bool waiting, running, failed;
	unsigned long deadline;
};
static struct bt411 bt411;

#ifdef MIEL412
#include "diag413.inc"
#else
#define event413 hci_recv_frame
#endif

static const struct h4_recv_pkt bt411_pkts[] = {
	{ H4_RECV_ACL, .recv = hci_recv_frame },
	{ H4_RECV_SCO, .recv = hci_recv_frame },
	{ H4_RECV_EVENT, .recv = event413 },
	{ H4_RECV_ISO, .recv = hci_recv_frame },
};

static int bt411_write(const u8 *p, unsigned int len)
{
#ifdef MIEL412
	bool frame = p == bt411.tx;
#endif
	int ret;

	while (len) {
		unsigned int n = min(len, 16U);

		ret = btif_tx410(p, n);
#ifdef MIEL412
		/* Четыре байта ACK не относятся к длине исходящего кадра. */
		if (frame)
			step413("tx", ret ? 0 : n, ret);
		else if (ret)
			step413("tx-ack", 0, ret);
#endif
		if (ret)
			return ret;
		p += n;
		len -= n;
	}
	return 0;
}

#ifdef MIEL412
/* В полном STP потерянный кадр передаётся с тем же seq после 4 x 7f.
 * Повторяем только Write Local Name, Write EIR и Write Class of Device.
 * Для WMT, GPS и ACL повтор запрещён. */
static int retry_command419(struct bt411 *b)
{
	static const u8 sync[] = { 0x7f, 0x7f, 0x7f, 0x7f };
	u32 lsr;
	int len, ret = 0;

	lockdep_assert_held(&b->io_lock);
	if (!b->running || !retry_cmd || retry_cmd->completed || retry_cmd->cancelled ||
	    retry_cmd->acked || retry_cmd->retries >= 3 || b->pending != retry_cmd->seq ||
	    time_before(jiffies, retry_cmd->next) || time_after_eq(jiffies, b->deadline) || b->rxskb)
		return 0;
	lsr = readl(fifo410 + 0x14);
	if (lsr & GENMASK(4, 1))
		return -EIO;
	if (lsr & BIT(0))
		return 0;
	/* Другой входящий канал мог продвинуть ACK, но не исходящий seq. */
	len = length417(retry_cmd->opcode);
	if (!len || stp411_length(b->tx) != len || b->tx[1] ||
	    b->tx[4] != HCI_COMMAND_PKT || b->tx[7] != len - 4 ||
	    get_unaligned_le16(b->tx + 5) != retry_cmd->opcode ||
	    !stp411_crc_ok(b->tx + 4, len))
		return -EPROTO;
	stp411_header(b->tx, b->pending, b->lastack, 0, len);
	spin_lock(&diag413_lock);
	retry_cmd->retries++;
	retry_cmd->next = jiffies + msecs_to_jiffies(180);
	hci413.stage = "resync";
	hci413.sent = 0;
	spin_unlock(&diag413_lock);
	ret = btif_tx410(sync, sizeof(sync));
	if (ret) {
		step413("resync", 0, ret);
		return ret;
	}
	ret = bt411_write(b->tx, len + 6);
	if (!ret)
		step413("ack-wait", 0, 0);
	return ret;
}
#endif

static int bt411_ack(struct bt411 *b)
{
	u8 h[4] = { 0x80 | b->lastack, 0, 0, 0 };

	h[3] = stp411_sum(h);
	return bt411_write(h, sizeof(h));
}

static int bt411_send_stp(struct bt411 *b, u8 type, const u8 *p,
			  unsigned int len)
{
	u16 crc;
	int ret;

	if (b->waiting)
		return -EBUSY;
	ret = stp411_header(b->tx, b->txseq, b->lastack, type, len);
	if (ret)
		return ret;
	memcpy(b->tx + 4, p, len);
	crc = crc16(0, p, len);
	b->tx[4 + len] = crc;
	b->tx[5 + len] = crc >> 8;
#ifdef MIEL412
	begin413(type, b->txseq, p, len);
#endif
	ret = bt411_write(b->tx, len + 6);
	if (ret)
		return ret;
#ifdef MIEL412
	step413("ack-wait", 0, 0);
#endif
	b->pending = b->txseq;
	b->txseq = (b->txseq + 1) & 7;
	b->waiting = true;
	b->deadline = jiffies + msecs_to_jiffies(2000);
	return 0;
}

/* Возвращает тип полезной нагрузки или отрицательную ошибку.
 * Нулевой кадр является ACK и не продвигает номер приёма. */
static int bt411_read(struct bt411 *b, unsigned int *len)
{
	u8 h[4];
	unsigned long end = jiffies + msecs_to_jiffies(200);
	int n, seq, ret;

	ret = btif_rx410(h, sizeof(h), end);
#ifdef MIEL412
	if (ret)
		step413("rx-header", 0, ret);
#endif
	if (ret)
		return ret;
#ifdef MIEL412
	/* Вне тела кадра четыре 7f синхронизируют STP. Это не ACK.
	 * Возвращаемся в цикл без сдвига seq и срока ожидания. */
	if (!memcmp(h, "\x7f\x7f\x7f\x7f", sizeof(h))) {
		atomic_inc(&sync418);
		return -EAGAIN;
	}
#endif
	n = stp411_length(h);
	if (n < 0) {
#ifdef MIEL412
		atomic_inc(&header418);
		step413("bad-header", 0, n);
#endif
		return n;
	}
	*len = n;
	if (n) {
		ret = btif_rx410(b->rx, n + 2, end);
#ifdef MIEL412
		if (ret)
			step413("rx-body", 0, ret);
#endif
		if (ret)
			return ret;
		/* Диагностический канал STP не участвует в нумерации WMT/HCI.
		 * Как в v410, дочитываем его целиком и отбрасываем. */
		if ((h[1] >> 4) == 5)
			return 5;
		if (!stp411_crc_ok(b->rx, n)) {
#ifdef MIEL412
			atomic_inc(&crc418);
			step413("bad-crc", 0, -EBADMSG);
#endif
			return -EBADMSG;
		}
	}
	/* NAK и повреждённый заголовок не освобождают ожидающий пакет. */
	if (!n && h[1])
		return -EPROTO;
	if (n) {
		seq = stp411_rxseq(b->rxseq, (h[0] >> 3) & 7);
		if (seq < 0)
			return seq;
	}
#ifdef MIEL412
	if (b->waiting && retry_cmd) {
		spin_lock(&diag413_lock);
		retry_cmd->received++;
		if ((h[0] & 7) != b->pending)
			retry_cmd->other_ack++;
		spin_unlock(&diag413_lock);
	}
#endif
	if (b->waiting && (h[0] & 7) == b->pending) {
		b->waiting = false;
#ifdef MIEL412
		ack413();
#endif
	}
	if (!n)
		return -EAGAIN;
	if (seq) {
		b->lastack = b->rxseq;
		b->rxseq = (b->rxseq + 1) & 7;
	}
	ret = bt411_ack(b);
	if (ret)
		return ret;
	return seq ? h[1] >> 4 : -EAGAIN;
}

#ifdef MIEL412
#include "gps412.inc"
#endif

/* После v410 последняя подтверждённая пара имеет номер 6.
 * Включение BT подтверждаем отдельным ответом WMT FUNC_CTRL. */
static int bt411_wmt_on(struct bt411 *b)
{
	static const u8 cmd[] = { 1, 6, 2, 0, 0, 1 };
	static const u8 evt[] = { 2, 6, 1, 0, 0 };
	struct miel_supply s;
	unsigned long end;
	unsigned int len;
	int ret;

	ret = miel_pwrap_snapshot(&s);
	if (ret)
		return ret;
	/* VCN33 уже удерживается владельцем CONNSYS. Не меняем общую
	 * линию при неподтверждённом запросе BT. */
	if (!(s.request.vcn33_bt & 1) || (s.status33 & 3) != 3)
		return -EACCES;
	b->txseq = 7;
	b->rxseq = 7;
	b->lastack = 6;
	ret = bt411_send_stp(b, 4, cmd, sizeof(cmd));
	if (ret)
		return ret;
	end = jiffies + msecs_to_jiffies(3000);
	while (time_before(jiffies, end)) {
		if (!(readl(fifo410 + 0x14) & 1)) {
			usleep_range(500, 1000);
			continue;
		}
		ret = bt411_read(b, &len);
		if (ret == -EAGAIN)
			continue;
		if (ret < 0)
			return ret;
		if (ret == 5) /* журнал контроллера */
			continue;
		if (ret != 4 || len != sizeof(evt) || memcmp(b->rx, evt, len) ||
		    b->waiting)
			return -EPROTO;
		return 0;
	}
	return -ETIMEDOUT;
}

static int bt411_open(struct hci_dev *hdev)
{
	unsigned long flags;
	int ret = 0;

	mutex_lock(&bt411.io_lock);
	spin_lock_irqsave(&bt411.txq.lock, flags);
	if (READ_ONCE(bt411.failed))
		ret = -EIO;
	else
		WRITE_ONCE(bt411.running, true);
	spin_unlock_irqrestore(&bt411.txq.lock, flags);
	mutex_unlock(&bt411.io_lock);
	return ret;
}

static int bt411_close(struct hci_dev *hdev)
{
	unsigned long flags;

	mutex_lock(&bt411.io_lock);
	spin_lock_irqsave(&bt411.txq.lock, flags);
	WRITE_ONCE(bt411.running, false);
#ifdef MIEL412
	spin_lock(&diag413_lock);
	if (retry_cmd)
		retry_cmd->cancelled = true;
	spin_unlock(&diag413_lock);
#endif
	spin_unlock_irqrestore(&bt411.txq.lock, flags);
	skb_queue_purge(&bt411.txq);
	kfree_skb(bt411.rxskb);
	bt411.rxskb = NULL;
	bt411.padding = 0;
	mutex_unlock(&bt411.io_lock);
	return 0;
}

static int bt411_flush(struct hci_dev *hdev)
{
	mutex_lock(&bt411.io_lock);
	skb_queue_purge(&bt411.txq);
	mutex_unlock(&bt411.io_lock);
	return 0;
}

static int bt411_send(struct hci_dev *hdev, struct sk_buff *skb)
{
	unsigned long flags;
	int ret = 0;

	if (skb->len + 1 > STP411_MAX)
		return -EMSGSIZE;
	/* HCI может вызвать send из атомарного контекста. */
	spin_lock_irqsave(&bt411.txq.lock, flags);
	if (!READ_ONCE(bt411.running) || READ_ONCE(bt411.failed))
		ret = -ENETDOWN;
	else
		__skb_queue_tail(&bt411.txq, skb);
	spin_unlock_irqrestore(&bt411.txq.lock, flags);
	return ret;
}

static int bt411_worker(void *arg)
{
	struct bt411 *b = arg;
	unsigned int len;
	int ret = 0;

	while (!kthread_should_stop()) {
		struct sk_buff *skb;
		u8 lsr = readl(fifo410 + 0x14);

		if (lsr == 0xff || (lsr & GENMASK(4, 1))) {
			ret = -EIO;
			break;
		}
		if (lsr & 1) {
			ret = bt411_read(b, &len);
			if (ret == 0) {
				mutex_lock(&b->io_lock);
				if (READ_ONCE(b->running))
					b->rxskb = h4_recv_skb(b->hdev, &b->alignment,
						       &b->padding, b->rxskb,
						       b->rx, len, bt411_pkts,
						       ARRAY_SIZE(bt411_pkts));
				if (IS_ERR(b->rxskb)) {
					ret = PTR_ERR(b->rxskb);
					b->rxskb = NULL;
				}
				mutex_unlock(&b->io_lock);
				if (ret < 0)
					break;
#ifdef MIEL412
			} else if (ret == 2 || ret == 6 || ret == 4) {
				gps412_rx(b, ret, len);
				ret = 0;
#endif
			} else if (ret >= 0 && ret != 4 && ret != 5 && ret != 0) {
				ret = -EPROTO;
				break;
			}
			if (ret < 0 && ret != -EAGAIN)
				break;
		}
		if (b->waiting && time_after_eq(jiffies, b->deadline)) {
			ret = -ETIMEDOUT;
#ifdef MIEL412
			step413("ack-timeout", 0, ret);
#endif
			break;
		}
#ifdef MIEL412
		if (b->waiting && retry_cmd && retry_cmd->retries < 3 &&
		    time_after_eq(jiffies, retry_cmd->next)) {
			mutex_lock(&b->io_lock);
			ret = retry_command419(b);
			mutex_unlock(&b->io_lock);
			if (ret)
				break;
		}
		ret = gps412_tx(b);
		if (ret)
			break;
		/* Ответ FUNC_CTRL делит окно STP с Bluetooth. */
		if (READ_ONCE(gps412.phase) == GPS412_EVENT) {
			usleep_range(500, 1000);
			continue;
		}
#endif
		if (!b->waiting) {
			mutex_lock(&b->io_lock);
			if (READ_ONCE(b->running) && (skb = skb_dequeue(&b->txq))) {
				/* Закрытие ждёт завершения записи в FIFO. */
				b->rx[0] = hci_skb_pkt_type(skb);
				if (skb_copy_bits(skb, 0, b->rx + 1, skb->len))
					ret = -EFAULT;
				else
					ret = bt411_send_stp(b, 0, b->rx, skb->len + 1);
				kfree_skb(skb);
			}
			mutex_unlock(&b->io_lock);
			if (ret < 0 && ret != -EAGAIN)
				break;
		}
		usleep_range(500, 1000);
	}
	if (ret < 0 && ret != -EAGAIN) {
		struct sk_buff *err;
		unsigned long flags;

		spin_lock_irqsave(&b->txq.lock, flags);
		WRITE_ONCE(b->failed, true);
		spin_unlock_irqrestore(&b->txq.lock, flags);
#ifdef MIEL412
		step413("transport", 0, ret);
		mutex_lock(&gps412.lock);
		gps412_fault(ret);
		mutex_unlock(&gps412.lock);
#endif
		mutex_lock(&b->io_lock);
		skb_queue_purge(&b->txq);
		scnprintf(bt411_state, sizeof(bt411_state), "transport:%d", ret);
		pr_err("MIEL411 Bluetooth %s; CONNSYS retained\n", bt411_state);
		if (READ_ONCE(b->running)) {
			err = bt_skb_alloc(3, GFP_KERNEL);
			if (err) {
				hci_skb_pkt_type(err) = HCI_EVENT_PKT;
				skb_put_u8(err, HCI_EV_HARDWARE_ERROR);
				skb_put_u8(err, 1);
				skb_put_u8(err, 0);
				hci_recv_frame(b->hdev, err);
			}
		}
		mutex_unlock(&b->io_lock);
		/* Держим task живым до kthread_stop: сохранённый указатель
		 * нельзя использовать после самостоятельного выхода потока. */
		while (!kthread_should_stop())
			msleep_interruptible(1000);
	}
	return 0;
}

static void start_bt411(void)
{
	struct bt411 *b = &bt411;
	int ret;

	if (!bt411_enable)
		return;
	ret = bt411_wmt_on(b);
	if (ret)
		goto fail;
	mutex_init(&b->io_lock);
	skb_queue_head_init(&b->txq);
	b->hdev = hci_alloc_dev();
	if (!b->hdev) {
		ret = -ENOMEM;
		goto fail;
	}
	b->hdev->bus = HCI_UART;
	/* MT6631 сообщает Sync Train, но отклоняет команду 0x0c77. */
	hci_set_quirk(b->hdev, HCI_QUIRK_BROKEN_SYNC_TRAIN);
	b->hdev->open = bt411_open;
	b->hdev->close = bt411_close;
	b->hdev->flush = bt411_flush;
	b->hdev->send = bt411_send;
#ifdef MIEL412
	gps412_init();
#endif
	b->thread = kthread_run(bt411_worker, b, "miel-bt411");
	if (IS_ERR(b->thread)) {
		ret = PTR_ERR(b->thread);
		goto free_dev;
	}
	ret = hci_register_dev(b->hdev);
	if (ret < 0) {
		kthread_stop(b->thread);
		goto free_dev;
	}
	scnprintf(bt411_state, sizeof(bt411_state), "registered");
	pr_info("MIEL411 Bluetooth HCI registered\n");
#ifdef MIEL412
	ret = gps412_register();
	if (ret)
		pr_warn("MIEL412 GPS unavailable %d\n", ret);
#endif
	return;
free_dev:
	hci_free_dev(b->hdev);
	b->hdev = NULL;
fail:
	/* Команда могла дойти до MCU. Не повторяем её и не выключаем
	 * общую линию питания, от которой зависит работающий Wi-Fi. */
	scnprintf(bt411_state, sizeof(bt411_state), "start:%d", ret);
	pr_err("MIEL411 Bluetooth %s; CONNSYS retained\n", bt411_state);
}
