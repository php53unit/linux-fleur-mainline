// SPDX-License-Identifier: GPL-2.0-only
#ifndef MIEL_STP411_H
#define MIEL_STP411_H
/* Типы u8/u16 и crc16 предоставляет вызывающая сторона. */
#define STP411_MAX 4095
static inline u8 stp411_sum(const u8 *h)
{
	return h[0] + h[1] + h[2];
}

static inline int stp411_header(u8 *h, unsigned int seq, unsigned int ack,
				unsigned int type, unsigned int len)
{
	if (seq > 7 || ack > 7 || type > 15 || !len || len > STP411_MAX)
		return -EINVAL;
	h[0] = 0x80 | (seq << 3) | ack;
	h[1] = (type << 4) | (len >> 8);
	h[2] = len;
	h[3] = stp411_sum(h);
	return 0;
}

static inline int stp411_length(const u8 *h)
{
	if ((h[0] & 0xc0) != 0x80 || h[3] != stp411_sum(h))
		return -EBADMSG;
	return ((h[1] & 15) << 8) | h[2];
}

static inline bool stp411_crc_ok(const u8 *p, unsigned int len)
{
	u16 crc = crc16(0, p, len);

	return p[len] == (u8)crc && p[len + 1] == (u8)(crc >> 8);
}

/* В окне допускается только один пакет. ACK с другим номером не
 * освобождает его, повторный входящий пакет не доставляется дважды. */
static inline int stp411_rxseq(unsigned int expected, unsigned int seq)
{
	if (seq == expected)
		return 1;
	if (seq == ((expected + 7) & 7))
		return 0;
	return -ESTALE;
}
#endif
