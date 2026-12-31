/* SPDX-License-Identifier: GPL-2.0-only */
/* Фиксируем только метаданные обмена. Полезная нагрузка, имя Bluetooth
 * и измерения GPS в параметры модуля не попадают. */
#include <linux/unaligned.h>

struct diag413 {
	const char *stage;
	unsigned int total, sent, ack;
	int error;
	u16 opcode;
	u8 type, seq;
};

static DEFINE_SPINLOCK(diag413_lock);
static atomic_t sync418, header418, crc418;

static int rx418_read(char *buf, const struct kernel_param *kp)
{
	return sysfs_emit(buf, "sync=%d header=%d crc=%d\n",
			  atomic_read(&sync418), atomic_read(&header418), atomic_read(&crc418));
}

static const struct kernel_param_ops rx418_ops = { .get = rx418_read };
module_param_cb(bt418_rx, &rx418_ops, NULL, 0400);

static struct diag413 hci413, gps413;
static struct diag413 *pending413;
static unsigned int name_complete413;
/* Данные о повторяемой команде сохраняем и после следующих команд HCI. */
static struct command419 {
	u16 opcode;
	unsigned int retries, other_ack, received;
	u8 seq;
	bool acked, completed, cancelled;
	unsigned long next;
} name415, eir417, class419, *retry_cmd;

static int name415_read(char *buf, const struct kernel_param *kp)
{
	struct command419 d;

	spin_lock(&diag413_lock);
	d = *(struct command419 *)kp->arg;
	spin_unlock(&diag413_lock);
	return sysfs_emit(buf, "seq=%u retries=%u rx=%u other_ack=%u ack=%u complete=%u\n",
			  d.seq, d.retries, d.received, d.other_ack, d.acked, d.completed);
}

static const struct kernel_param_ops name415_ops = { .get = name415_read };
module_param_cb(bt415_name, &name415_ops, &name415, 0400);
module_param_cb(bt417_eir, &name415_ops, &eir417, 0400);
module_param_cb(bt419_class, &name415_ops, &class419, 0400);

static int length417(u16 op)
{
	switch (op) {
	case HCI_OP_WRITE_LOCAL_NAME: return 252;
	case HCI_OP_WRITE_EIR: return 245;
	case HCI_OP_WRITE_CLASS_OF_DEV: return 7;
	default: return 0;
	}
}

/* Только полные идемпотентные команды HCI. Данные ACL и GPS могут
 * содержать те же байты, поэтому отдельно проверяем канал и H:4. */
static struct command419 *retry_target419(u8 type, const u8 *data, unsigned int n)
{
	u16 op;

	if (type || n < 4 || data[0] != HCI_COMMAND_PKT || data[3] != n - 4)
		return NULL;
	op = get_unaligned_le16(data + 1);
	if (n != length417(op))
		return NULL;
	switch (op) {
	case HCI_OP_WRITE_LOCAL_NAME: return &name415;
	case HCI_OP_WRITE_EIR: return &eir417;
	case HCI_OP_WRITE_CLASS_OF_DEV: return &class419;
	default: return NULL;
	}
}

static int read413(char *buf, const struct kernel_param *kp)
{
	struct diag413 d;
	unsigned int complete;

	spin_lock(&diag413_lock);
	d = *(struct diag413 *)kp->arg;
	complete = name_complete413;
	spin_unlock(&diag413_lock);
	return sysfs_emit(buf, "%s type=%u op=%04x seq=%u bytes=%u/%u ack=%u err=%d name_done=%u\n",
			  d.stage ?: "idle", d.type, d.opcode, d.seq, d.sent,
			  d.total, d.ack, d.error, complete);
}

static const struct kernel_param_ops diag413_ops = { .get = read413 };
module_param_cb(bt413_diag, &diag413_ops, &hci413, 0400);
module_param_cb(gps413_diag, &diag413_ops, &gps413, 0400);

static void begin413(u8 type, u8 seq, const u8 *data, unsigned int n)
{
	struct diag413 *d = type ? &gps413 : &hci413;
	bool ctl = type == 4 && n == 6 && data[1] == 6;

	/* FUNC_CTRL при начальном включении BT относится к HCI. */
	if (ctl) {
		type = data[4];
		d = type ? &gps413 : &hci413;
	}
	spin_lock(&diag413_lock);
	*d = (struct diag413) {
		.stage = "tx", .type = type, .seq = seq, .total = n + 6,
		.opcode = ctl ? 6 : (!type && n >= 4 && data[0] == HCI_COMMAND_PKT ?
				    get_unaligned_le16(data + 1) : 0),
	};
	pending413 = d;
	retry_cmd = ctl ? NULL : retry_target419(type, data, n);
	if (retry_cmd) {
		*retry_cmd = (struct command419) { .opcode = d->opcode, .seq = seq,
			.next = jiffies + msecs_to_jiffies(180) };
	}
	spin_unlock(&diag413_lock);
}

static void step413(const char *stage, unsigned int sent, int error)
{
	struct diag413 *d;

	spin_lock(&diag413_lock);
	d = pending413;
	if (d && !d->error) {
		d->stage = stage;
		d->sent += sent;
		d->error = error;
	}
	spin_unlock(&diag413_lock);
}

static void ack413(void)
{
	spin_lock(&diag413_lock);
	if (pending413) {
		if (retry_cmd)
			retry_cmd->acked = true;
		pending413->ack = 1;
		pending413->stage = "acked";
		pending413 = NULL;
	}
	spin_unlock(&diag413_lock);
}

static void gps_error413(int err)
{
	spin_lock(&diag413_lock);
	if (!gps413.error) {
		gps413.stage = READ_ONCE(bt411.failed) ? "shared-stop" : "gps-event";
		gps413.error = err;
	}
	spin_unlock(&diag413_lock);
}

static int event413(struct hci_dev *dev, struct sk_buff *skb)
{
	/* Разбор после сборки H:4, в том числе на границе кадров STP. */
	if (skb->len >= 6 && skb->data[0] == HCI_EV_CMD_COMPLETE) {
		u16 op = get_unaligned_le16(skb->data + 3);

		spin_lock(&diag413_lock);
		if (op == HCI_OP_WRITE_LOCAL_NAME && !skb->data[5])
			name_complete413++;
		if (retry_cmd && retry_cmd->opcode == op)
			retry_cmd->completed = true;
		if (length417(op) && hci413.opcode == op && hci413.ack)
			hci413.stage = skb->data[5] ? "hci-reject" : "hci-complete";
		spin_unlock(&diag413_lock);
	}
	/* Command Status тоже означает, что команда дошла до контроллера. */
	if (skb->len >= 6 && skb->data[0] == HCI_EV_CMD_STATUS) {
		spin_lock(&diag413_lock);
		if (retry_cmd && retry_cmd->opcode == get_unaligned_le16(skb->data + 4))
			retry_cmd->cancelled = true;
		spin_unlock(&diag413_lock);
	}
	return hci_recv_frame(dev, skb);
}
