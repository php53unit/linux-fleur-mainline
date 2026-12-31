// SPDX-License-Identifier: GPL-2.0-only
#include <linux/crc16.h>
#include <linux/delay.h>
#include <linux/jiffies.h>
#ifdef VIRT405
#include "mock410.inc"
#else
#include "btif410.inc"
#endif

static char stp410[40] = "idle:0:00";
module_param_string(stp410, stp410, sizeof(stp410), 0400);
static char cal410[230] = "none";
module_param_string(cal410, cal410, sizeof(cal410), 0400);

struct wmt_cmd410 {
	const char *stage;
	u8 txlen, rxlen;
	u8 tx[9], rx[10];
};

/* Из wmt_ic_soc.c для уже загруженных ROM-патчей. Смена формата STP
 * подтверждается отдельным запросом после переключения. Профиль 6631
 * уже определён владельцем. Команд отключения питания здесь нет. */
static const struct wmt_cmd410 cmds410[] = {
	{ "query", 5, 10, {1, 4, 1, 0, 4}, {2, 4, 6, 0, 0, 4, 0x11, 0, 0, 0} },
	{ "mode", 9, 6, {1, 4, 5, 0, 3, 0xdb, 0x0e, 0x68, 1}, {2, 4, 2, 0, 0, 3} },
	{ "full", 5, 10, {1, 4, 1, 0, 4}, {2, 4, 6, 0, 0, 4, 0xdb, 0x0e, 0x68, 1} },
	{ "chip", 9, 5, {1, 2, 5, 0, 0x11, 0x81, 0x67, 0, 0}, {2, 2, 1, 0, 0} },
	{ "adie", 5, 9, {1, 2, 1, 0, 0x12}, {2, 2, 5, 0, 0} },
	{ "coex", 6, 5, {1, 0x10, 2, 0, 0x15, 1}, {2, 0x10, 1, 0, 0} },
	{ "tssi", 8, 5, {1, 2, 4, 0, 0x10, 3, 0x80, 0x0e}, {2, 2, 1, 0, 0} },
	{ "ant", 8, 6, {1, 0x14, 4, 0, 7, 2, 0, 2}, {2, 0x14, 2, 0, 0, 7} },
	{ "cal", 5, 6, {1, 0x14, 1, 0, 1}, {2, 0x14, 2, 0, 0, 1} },
};

static u8 sum410(const u8 *p)
{
	return p[0] + p[1] + p[2];
}

static int exchange410(unsigned int index)
{
	const struct wmt_cmd410 *cmd = &cmds410[index];
	bool full = index >= 2;
	u8 seq = full ? index - 2 : 0;
	u8 tx[16] = {0x80, 0x40, cmd->txlen}, head[4], rx[560];
	u8 ack[] = {0x80 | seq, 0, 0, 0x80 | seq};
	unsigned long end;
	u16 crc;
	unsigned int rxlen;
	int ret;

	memcpy(tx + 4, cmd->tx, cmd->txlen);
	if (full) {
		tx[0] |= (seq << 3) | ((seq + 7) & 7);
		tx[3] = sum410(tx);
		crc = crc16(0, cmd->tx, cmd->txlen);
		tx[4 + cmd->txlen] = crc;
		tx[5 + cmd->txlen] = crc >> 8;
	}
	ret = btif_tx410(tx, cmd->txlen + 6);
	if (ret)
		return ret;
	end = jiffies + msecs_to_jiffies(index == 8 ? 5000 : 750);
	/* Диагностика прошивки имеет отдельный канал и не меняет
	 * номера WMT. Штатный обработчик пропускает два байта CRC. */
	for (unsigned int frames = 0, acks = 0; ; ) {
		unsigned int len;
		u8 chunk[16];

		if (time_after_eq(jiffies, end))
			return -ETIMEDOUT;
		ret = btif_rx410(head, sizeof(head), end);
		if (ret)
			return ret;
		if (full && !memcmp(ack, head, sizeof(ack)) && !acks++)
			continue;
		if (index != 8 || (head[0] & 0xc0) != 0x80 ||
		    (head[1] & 0xf0) != 0x50 || head[3] != sum410(head))
			break;
		len = ((head[1] & 0xf) << 8) | head[2];
		if (!len || len > 2048 || ++frames > 8)
			return -EPROTO;
		/* Сохраняем исходный заголовок и до 108 байт данных вместе
		 * с двухбайтовым хвостом у кадров наблюдаемого размера. */
		if (frames == 1)
			scnprintf(cal410, sizeof(cal410), "d%*phN", 4, head);
		len += 2;
		for (unsigned int offset = 0; len; ) {
			unsigned int n = min_t(unsigned int, len, sizeof(chunk));
			unsigned int saved = 0;

			if (time_after_eq(jiffies, end))
				return -ETIMEDOUT;
			ret = btif_rx410(chunk, n, end);
			if (ret)
				return ret;
			if (frames == 1 && offset < 110) {
				saved = min(n, 110 - offset);
				scnprintf(cal410 + 9 + offset * 2,
					  sizeof(cal410) - 9 - offset * 2,
					  "%*phN", saved, chunk);
			}
			len -= n;
			offset += n;
		}
	}
	if (index == 8)
		scnprintf(cal410, sizeof(cal410), "h%*phN", 4, head);
	rxlen = ((head[1] & 0xf) << 8) | head[2];
	if ((head[1] & 0xf0) != 0x40 ||
	    (rxlen != cmd->rxlen && !(index == 8 && rxlen == 558)) ||
	    head[3] != (full ? sum410(head) : 0))
		return -EPROTO;
	if (head[0] != (0x80 | (seq << 3) | seq))
		return -ESTALE;
	ret = btif_rx410(rx, rxlen + 2, end);
	if (ret)
		return ret;
	crc = full ? crc16(0, rx, rxlen) : 0;
	if (rx[rxlen] != (u8)crc || rx[rxlen + 1] != crc >> 8)
		return -EBADMSG;
	if (index == 8 && rxlen == 558) {
		/* Продолжение длинного события не используется как адрес
		 * или команда. Проверяем длину WMT внутри кадра STP. */
		scnprintf(cal410, sizeof(cal410), "x%*phN", 6, rx);
		if (rx[0] != 2 || rx[1] != 0x14 ||
		    (rx[2] | (rx[3] << 8)) != rxlen - 4)
			return -EPROTO;
		if (rx[4])
			return -EREMOTEIO;
		if (rx[5] > 1)
			return -EPROTO;
		return btif_tx410(ack, sizeof(ack));
	}
	if (index == 8 && rx[0] == 2 && rx[1] == 0x14)
		scnprintf(cal410, sizeof(cal410), "w%*phN", 6, rx);
	/* В штатном WMT событие 0x14 не сравнивают с шаблоном целиком.
	 * Принимаем только два варианта хвоста. Статус, длина и opcode
	 * обязательны, ответ восстановления 0x02 не подходит. */
	if (index == 8 && !memcmp(rx, cmd->rx, 5) && rx[5] <= 1)
		return btif_tx410(ack, sizeof(ack));
	/* Как get_a_die_script в Xiaomi, проверяем префикс события. */
	if (memcmp(rx, cmd->rx, index == 4 ? 5 : cmd->rxlen))
		return rx[4] ? -EREMOTEIO : -EPROTO;
	return full ? btif_tx410(ack, sizeof(ack)) : 0;
}

static int start_stp410(struct conn_hw *hw)
{
	unsigned int i, mask = 0;
	const char *stage = "btif";
	int ret = btif_open410(hw);

	if (ret)
		goto out;
	for (i = 0; i < ARRAY_SIZE(cmds410); i++) {
		stage = cmds410[i].stage;
		ret = check407(&owner407);
		if (ret)
			goto out;
		ret = exchange410(i);
		if (ret)
			goto out;
		mask |= BIT(i);
		if (i == 1)
			msleep(10);
		if (i == 4)
			msleep(5);
	}
	stage = "lease";
	ret = check407(&owner407);
	if (!ret)
		stage = "ready";
out:
	scnprintf(stp410, sizeof(stp410), "%s:%d:%02x", stage, ret, mask);
	pr_info("MIEL410 stp=%s\n", stp410);
	return ret;
}
