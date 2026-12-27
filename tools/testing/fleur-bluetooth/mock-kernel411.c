// SPDX-License-Identifier: GPL-2.0-only
/* Проверка настоящего HCI-транспорта с моделью BTIF в ARM64 QEMU. */
#include <linux/module.h>
#include <linux/io.h>
#include <linux/jiffies.h>
#include <linux/crc16.h>
#include <linux/spinlock.h>
#include "miel-pwrap.h"
#include "stp411.h"

static DEFINE_SPINLOCK(mock_lock);
static u8 incoming[8192], outgoing[STP411_MAX + 6], reply[260];
static unsigned int rd, wr, collected, peer_seq = 7;
static unsigned int mock_reset, mock_frag, mock_page2;
static bool fault_crc;
module_param(mock_reset, uint, 0400);
module_param(mock_frag, uint, 0400);
module_param(mock_page2, uint, 0400);
module_param(fault_crc, bool, 0400);

int miel_pwrap_snapshot(struct miel_supply *out)
{
	memset(out, 0, sizeof(*out));
	out->request.vcn33_bt = 1;
	out->status33 = 3;
#ifdef GPS412_MODEL
	out->request.vcn18 = out->request.vcn28 = 1;
	out->status18 = out->status28 = 3;
#endif
	return 0;
}

static u32 mock_status(void)
{
	return READ_ONCE(rd) != READ_ONCE(wr) ? 1 : 0;
}

static int mock_reply(unsigned int type, unsigned int ack, const u8 *data,
		      unsigned int len, bool corrupt)
{
	u8 frame[272];
	u16 crc;

	if (len > sizeof(reply) || wr - rd + len + 6 > sizeof(incoming))
		return -ENOSPC;
	if (stp411_header(frame, peer_seq, ack, type, len))
		return -EINVAL;
	memcpy(frame + 4, data, len);
	crc = crc16(0, data, len);
	frame[4 + len] = crc ^ (corrupt ? 1 : 0);
	frame[5 + len] = crc >> 8;
	for (unsigned int i = 0; i < len + 6; i++)
		incoming[wr++ % sizeof(incoming)] = frame[i];
	peer_seq = (peer_seq + 1) & 7;
	return 0;
}

#ifdef GPS412_MODEL
#include "mock412.inc"
static unsigned int name_fault;
static u8 original_name[258];
static bool last_name, resync;
module_param(name_fault, uint, 0600);
#endif

static int btif_tx410(const u8 *p, u32 n)
{
	unsigned long flags;
	int len, ret = 0;
	unsigned int seq, type;
	const u8 *payload;

	spin_lock_irqsave(&mock_lock, flags);
	if (!n || collected + n > sizeof(outgoing)) {
		ret = -EMSGSIZE;
		goto out;
	}
#ifdef GPS412_MODEL
	if (!collected && n == 4 && !memcmp(p, "\x7f\x7f\x7f\x7f", 4)) {
		if (resync || !last_name)
			ret = -EPROTO;
		resync = true;
		goto out;
	}
	if (n > 16) {
		ret = -EMSGSIZE;
		goto out;
	}
	if (READ_ONCE(name_fault) == 1 && !collected && n == 13 &&
	    p[4] == 1 && p[5] == 0x24 && p[6] == 0x0c) {
		ret = -ETIMEDOUT;
		goto out;
	}
	if (READ_ONCE(name_fault) == 1 &&
	    ((collected == 256 && outgoing[5] == 0x13) ||
	     (collected == 240 && outgoing[5] == 0x52)) &&
	    outgoing[4] == 1 && outgoing[6] == 0x0c) {
		ret = -ETIMEDOUT;
		goto out;
	}
#endif
	memcpy(outgoing + collected, p, n);
	collected += n;
	if (collected < 4)
		goto out;
	len = stp411_length(outgoing);
	if (len < 0) {
		ret = len;
		goto out;
	}
	if (collected < (len ? len + 6 : 4))
		goto out;
	if (collected != (len ? len + 6 : 4)) {
		ret = -EPROTO;
		goto out;
	}
	if (!len)
		goto complete;
	if (!stp411_crc_ok(outgoing + 4, len)) {
		ret = -EBADMSG;
		goto out;
	}
	seq = (outgoing[0] >> 3) & 7;
	type = outgoing[1] >> 4;
	payload = outgoing + 4;
#ifdef GPS412_MODEL
	if (resync) {
		/* Повтор сохраняет seq и всё тело, включая CRC. */
		if ((len != 252 && len != 245 && len != 7) || seq != ((original_name[0] >> 3) & 7) ||
		    memcmp(outgoing + 1, original_name + 1, 2) ||
		    memcmp(outgoing + 4, original_name + 4, len + 2)) {
			ret = -EPROTO;
			goto complete;
		}
	}
	last_name = false;
#endif
	if (type == 4 && len == 6 && !memcmp(payload, "\x01\x06\x02\x00\x00\x01", 6)) {
		const u8 evt[] = { 2, 6, 1, 0, 0 };

		ret = mock_reply(4, seq, evt, sizeof(evt), false);
#ifdef GPS412_MODEL
	} else if (type == 4 && len == 6 && !memcmp(payload, "\x01\x06\x02\x00", 4) &&
		   (payload[4] == 2 || payload[4] == 6) && payload[5] <= 1) {
		ret = mock_gps412(seq, payload);
	} else if ((type == 2 || type == 6) && (gps_mask & BIT(type)) && len <= 120) {
		ret = mock_reply(type, seq, payload, len, false);
#endif
	} else if (type == 0 && len >= 4 && payload[0] == 1) {
		unsigned int extra = 0;
		u16 opcode = payload[1] | (payload[2] << 8);

		memset(reply, 0, sizeof(reply));
		reply[0] = 4;
		reply[1] = 0x0e;
		reply[3] = 1;
		reply[4] = payload[1];
		reply[5] = payload[2];
		switch (opcode) {
#ifdef GPS412_MODEL
		case 0x0c24:
		case 0x0c52:
		case 0x0c13: {
			unsigned int fault = READ_ONCE(name_fault);
			u8 ack[4] = { 0x80 | seq, 0, 0, 0 };

			if (len != (opcode == 0x0c13 ? 252 : opcode == 0x0c52 ? 245 : 7) ||
			    payload[3] != len - 4 || n != ((len + 6) % 16)) {
				ret = -EPROTO;
				goto complete;
			}
			last_name = true;
			if (!resync)
				memcpy(original_name, outgoing, len + 6);
			if (!fault || (resync && (fault == 7 || fault == 8)))
				break;
			if (fault == 10 || fault == 11 || fault == 13) {
				for (unsigned int i = 0; i < 4; i++)
					incoming[wr++ % sizeof(incoming)] =
						fault == 11 && i == 3 ? 0x80 : 0x7f;
				if (fault == 10)
					break;
				goto complete;
			}
			if (fault == 14) {
				/* Статус HCI с запоздалым номером ACK запрещает повтор. */
				u8 status[] = { 4, 15, 4, 0, 1, payload[1], payload[2] };

				ret = mock_reply(0, (seq + 7) & 7, status, sizeof(status), false);
				goto complete;
			}
			if (fault == 12) {
				reply[2] = 4;
				ret = mock_reply(0, seq, reply, 7, true);
				goto complete;
			}
			if (fault == 9) {
				/* HCI уже завершил команду, но ACK от предыдущего кадра. */
				seq = (seq + 7) & 7;
				break;
			}
			if (fault == 2 || fault == 7)
				goto complete;
			if (fault == 5 || fault == 8)
				ack[0] = 0x80 | ((seq + 7) & 7);
			if (fault == 6) {
				ack[0] |= peer_seq << 3;
				ack[2] = 7;
			}
			ack[3] = stp411_sum(ack);
			for (unsigned int i = 0; i < (fault == 3 ? 2 : 4); i++)
				incoming[wr++ % sizeof(incoming)] = ack[i];
			goto complete;
		}
#endif
		case 0x0c03: mock_reset++; break;
		case 0x1001: /* Версия HCI 1.1 */
			extra = 8;
			reply[7] = 3;
			reply[10] = 3;
			reply[11] = 0x46;
			break;
		case 0x1002: extra = 64; break;
		case 0x1003:
			extra = 8;
			reply[14] = 0x80; /* Есть расширенные страницы. */
			break;
		case 0x1004:
			extra = 10;
			reply[7] = payload[4];
			reply[8] = 2;
			if (payload[4] == 2) {
				mock_page2++;
				reply[9] = 0x05; /* Sync Train ошибочно объявлен. */
				reply[10] = 0x03;
			}
			break;
		case 0x0c77:
			/* Если команда ушла, модель воспроизводит отказ MT6631. */
			ret = -EOPNOTSUPP;
			goto complete;
		case 0x1009:
			extra = 6;
			memcpy(reply + 7, "\x01\x02\x03\x04\x05\x06", 6);
			break;
		case 0x1005:
			extra = 7;
			memcpy(reply + 7, "\x00\x04\x40\x08\x00\x02\x00", 7);
			break;
		case 0x0c23: extra = 3; break;
		case 0x0c14: extra = 248; break;
		case 0x0c25: extra = 2; break;
		case 0x0c38: extra = 1; reply[7] = 1; break;
		case 0x0c39:
			extra = 4;
			memcpy(reply + 7, "\x01\x33\x8b\x9e", 4);
			break;
		default: break;
		}
		reply[2] = 4 + extra;
		if (opcode == 0x0c03 && !fault_crc && !mock_frag) {
			/* H:4 разделён между STP-кадрами. Повтор первого
			 * кадра не должен попасть в сборщик H:4 дважды. */
			unsigned int first = peer_seq;

			ret = mock_reply(0, seq, reply, 3, false);
			if (ret)
				goto complete;
			peer_seq = first;
			ret = mock_reply(0, seq, reply, 3, false);
			if (ret)
				goto complete;
			ret = mock_reply(0, seq, reply + 3, 4 + extra, false);
			if (!ret)
				mock_frag++;
		} else {
			ret = mock_reply(0, seq, reply, 7 + extra, fault_crc);
#ifdef GPS412_MODEL
			if (!ret && (opcode == 0x0c13 || opcode == 0x0c52 || opcode == 0x0c24) && READ_ONCE(name_fault) == 8) {
				peer_seq = (peer_seq + 7) & 7;
				ret = mock_reply(0, seq, reply, 7 + extra, false);
			}
#endif
			if (!ret && !fault_crc && opcode == 0x200c &&
			    len >= 6 && payload[4] == 1) {
				/* Асинхронное объявление после включения сканирования. */
				const u8 adv[] = {
					4, 0x3e, 12, 2, 1, 0, 0,
					1, 2, 3, 4, 5, 6, 0, 0xc0
				};
				ret = mock_reply(0, seq, adv, sizeof(adv), false);
			}
		}
	} else {
		ret = -EPROTO;
	}
complete:
#ifdef GPS412_MODEL
	resync = false;
#endif
	collected = 0;
out:
	spin_unlock_irqrestore(&mock_lock, flags);
	return ret;
}

static int btif_rx410(u8 *p, u32 n, unsigned long end)
{
	unsigned long flags;
	int ret = 0;

	spin_lock_irqsave(&mock_lock, flags);
	if (wr - rd < n) {
		ret = -ETIMEDOUT;
		goto out;
	}
	while (n--)
		*p++ = incoming[rd++ % sizeof(incoming)];
out:
	spin_unlock_irqrestore(&mock_lock, flags);
	return ret;
}

/* Подмена только в тестовом модуле. */
#undef readl
#define readl(addr) mock_status()
#define fifo410 ((void __iomem *)0)
#include "bt411.inc"

static int __init mock_init(void)
{
#ifdef GPS412_MODEL
	u8 sample[] = { 1, 0x24, 0x0c, 3, 1, 2, 3 };

	if (retry_target419(0, sample, 7) != &class419 ||
	    retry_target419(2, sample, 7) || retry_target419(4, sample, 7) ||
	    retry_target419(6, sample, 7) || retry_target419(0, sample, 6))
		return -EINVAL;
	sample[0] = HCI_ACLDATA_PKT;
	if (retry_target419(0, sample, 7))
		return -EINVAL;
	sample[0] = HCI_COMMAND_PKT;
	sample[1] = 0x25;
	if (retry_target419(0, sample, 7))
		return -EINVAL;
#endif
	bt411_enable = true;
	start_bt411();
	return strcmp(bt411_state, "registered") ? -ENODEV : 0;
}

static void __exit mock_exit(void)
{
#ifdef GPS412_MODEL
	gps412_unregister();
#endif
	hci_unregister_dev(bt411.hdev);
	kthread_stop(bt411.thread);
	kfree_skb(bt411.rxskb);
	skb_queue_purge(&bt411.txq);
	hci_free_dev(bt411.hdev);
}

module_init(mock_init);
module_exit(mock_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Модель BTIF для проверки транспорта Miel");
