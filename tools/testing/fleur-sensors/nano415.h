/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_NANO415_H
#define FLEUR_NANO415_H
#include "nano413.h"

enum { SCP415_SENSOR = 8, SCP415_READY = 12, SCP415_CHRE = 24,
       SCP415_TOKEN = 25, N_CFG = 4, N_NOTIFY = 6, N_WRITE = 0x1091 };

struct scp415_map {
	u64 lk, lk_size, share, share_size, sens;
	bool lk_nomap, share_nomap, exclusive, emi7, clocks, dvfs;
};

struct scp415_state {
	bool ready, init;
	u32 base;
};

/* Резерв LK не заменяет отдельную область обмена. Адрес SENS_MEM_ID
 * зависит от конфигурации VOW и должен поступить от владельца памяти. */
static int scp415_begin(struct scp415_state *s, const struct scp415_map *m)
{
	memset(s, 0, sizeof(*s));
	if (!m->exclusive || !m->emi7 || !m->clocks || !m->dvfs ||
	    !m->lk_nomap || !m->share_nomap)
		return -EACCES;
	if (m->lk != 0x9fc00000 || m->lk_size != 0x300000 ||
	    m->share_size != 0x320000 || m->share < 0x50000000 ||
	    m->share > 0x90000000 - m->share_size || (m->share & 0xffffff) ||
	    m->sens < m->share || m->sens > m->share + m->share_size - 0x100000 ||
	    (m->sens & 3))
		return -ERANGE;
	s->base = m->sens;
	return 0;
}

/* MT6781, ABI Xiaomi v01. RX перед TX в TCM, обе ячейки перед RTOS.
 * Разбирается только копия одной RX-ячейки, без чтения регистров. */
enum { SCP422_SLOT = 288, SCP422_HEADER = 16, SCP422_RX = 0x800 - 2 * SCP422_SLOT };

static int scp422_event(struct scp415_state *s, u32 offset, const u8 *slot, size_t len)
{
	const u8 *msg;
	u32 ipi, n;

	if (!s->base)
		return -EACCES;
	if (offset != SCP422_RX)
		return -ERANGE;
	if (len != SCP422_SLOT)
		return -EMSGSIZE;
	ipi = get_unaligned_le32(slot);
	n = get_unaligned_le32(slot + 4);
	if (n > SCP422_SLOT - SCP422_HEADER)
		return -EMSGSIZE;
	msg = slot + SCP422_HEADER;
	if (ipi == SCP415_READY && n == 4 && get_unaligned_le32(msg) == 0xc0000)
		s->ready = true;
	else if (ipi == SCP415_SENSOR && n == N_FRAME && msg[1] == N_NOTIFY && !msg[2])
		s->init = true;
	else
		return -EPROTO;
	return 0;
}

static int scp415_config(const struct scp415_state *s, u8 fifo[16], u8 tx[N_FRAME])
{
	if (!s->base || !s->ready || !s->init)
		return -EAGAIN;
	memset(fifo, 0, 16);
	put_unaligned_le32((0x100000 - 16) / 44 * 44, fifo + 8);
	memset(tx, 0, N_FRAME);
	tx[1] = N_CFG;
	put_unaligned_le32(s->base, tx + 4);
	return 0;
}

/* NanoHub считает CRC по словам little-endian с нулевым дополнением. */
static u32 nano415_crc(const u8 *p, size_t n)
{
	u32 crc = ~0U;

	for (size_t i = 0; i < n; i += 4) {
		for (unsigned int j = 0; j < 4 && i + j < n; j++)
			crc ^= (u32)p[i + j] << (8 * j);
		for (int bit = 0; bit < 32; bit++)
			crc = (crc << 1) ^ ((crc & BIT(31)) ? 0x04c11db7 : 0);
	}
	return crc;
}

static void nano415_packet(u8 *p, u32 seq, u32 reason, const u8 *data, u8 size)
{
	p[0] = 0x31;
	put_unaligned_le32(seq, p + 1);
	put_unaligned_le32(reason, p + 5);
	p[9] = size;
	if (size)
		memcpy(p + 10, data, size);
	put_unaligned_le32(nano415_crc(p, 10 + size), p + 10 + size);
}

static int nano415_reply(const u8 *p, size_t n, u32 seq, bool ack)
{
	if (n < 14 || n != p[9] + 14)
		return -EMSGSIZE;
	if (p[0] != 0x31 || nano415_crc(p, n - 4) != get_unaligned_le32(p + n - 4))
		return -EBADMSG;
	if (get_unaligned_le32(p + 1) != seq)
		return -ESTALE;
	if (ack)
		return get_unaligned_le32(p + 5) == 0 ? 0 : -EREMOTEIO;
	return get_unaligned_le32(p + 5) == N_WRITE && p[9] == 1 && p[10] ?
		0 : -EREMOTEIO;
}

static void nano415_enable(u8 tx[34], u32 seq)
{
	u8 cmd[20] = {0};

	put_unaligned_le32(0x300, cmd);
	put_unaligned_le32(50 * 1024, cmd + 12);
	cmd[16] = 1; /* SENSOR_TYPE_ACCELEROMETER, не ID_ACCELEROMETER */
	cmd[17] = 1;
	nano415_packet(tx, seq, N_WRITE, cmd, sizeof(cmd));
}
#endif
