// SPDX-License-Identifier: GPL-2.0
#ifndef MIEL_MD1_CCIF_MMIO_H
#define MIEL_MD1_CCIF_MMIO_H

#include <linux/io.h>
#include <linux/unaligned.h>
#include "md1-ccif.h"

#define MD1_CCIF_BUSY 0x04
#define MD1_CCIF_TCHNUM 0x0c
#define MD1_CCIF_RCHNUM 0x10
#define MD1_CCIF_ACK 0x14
#define MD1_CCCI_HEADER_SIZE 16
#define MD1_CCCI_INIT_CHECK 0x5555ffff

/* Вызывающий код удерживает единственного владельца TX и публикует SRAM. */
static inline int md1_ccif_kick(void __iomem *base, unsigned int channel)
{
	if (channel >= 16)
		return -EINVAL;
	if (readl(base + MD1_CCIF_BUSY) & BIT(channel))
		return -EBUSY;
	writel(BIT(channel), base + MD1_CCIF_BUSY);
	writel(channel, base + MD1_CCIF_TCHNUM);
	return 0;
}

static inline u16 md1_ccif_take_irq(void __iomem *base)
{
	u16 pending = readl(base + MD1_CCIF_RCHNUM);

	if (pending)
		writel(pending, base + MD1_CCIF_ACK);
	return pending;
}

static inline int md1_ccci_boot_event(const void *frame, size_t length,
				     size_t hs1_payload_size, enum md1_event *event)
{
	const u8 *bytes = frame;
	u32 message, reserved;

	if (length < MD1_CCCI_HEADER_SIZE)
		return -EMSGSIZE;
	if (get_unaligned_le16(bytes + 8) != 0)
		return -EPROTO;
	message = get_unaligned_le32(bytes + 4);
	reserved = get_unaligned_le32(bytes + 12);
	if (message == 4 && reserved == 0x45584350) {
		*event = MD1_EXCEPTION;
		return 0;
	}
	if (message)
		return -EPROTO;

	/* data[1] на RX содержит код сообщения, длину даёт транспорт. */
	if (reserved == MD1_CCCI_INIT_CHECK) {
		if (length - MD1_CCCI_HEADER_SIZE != hs1_payload_size)
			return -EMSGSIZE;
		*event = MD1_HS1;
	} else {
		if (length != MD1_CCCI_HEADER_SIZE)
			return -EMSGSIZE;
		*event = MD1_HS2;
	}
	return 0;
}
/* Снимок RX-очереди уже синхронизирован поставщиком транспорта. */
static inline int md1_ccif_ring_event(const u8 *ring, u32 capacity, u32 read,
				     u32 write, size_t hs1_payload_size,
				     enum md1_event *event, u32 *next)
{
	u8 header[8], ccci[MD1_CCCI_HEADER_SIZE], footer[8];
	u32 available, length, aligned, i;
	int ret;

	if (capacity < 32 || capacity > U32_MAX / 2 ||
	    read >= capacity || write >= capacity)
		return -EINVAL;
	available = write >= read ? write - read : capacity - read + write;
	if (available < 32)
		return -EAGAIN;
	for (i = 0; i < sizeof(header); i++)
		header[i] = ring[(read + i) % capacity];
	if (get_unaligned_le32(header) != 0xaabbaabb)
		return -EBADMSG;
	length = get_unaligned_le32(header + 4);
	if (length < MD1_CCCI_HEADER_SIZE || length > capacity - 16)
		return -EMSGSIZE;
	aligned = ALIGN(length, 8);
	if (aligned + 16 > available)
		return -EAGAIN;
	for (i = 0; i < sizeof(footer); i++)
		footer[i] = ring[(read + 8 + aligned + i) % capacity];
	if (get_unaligned_le32(footer) != 0xccddeeff ||
	    get_unaligned_le32(footer + 4) != 0xccddeeff)
		return -EBADMSG;
	for (i = 0; i < sizeof(ccci); i++)
		ccci[i] = ring[(read + 8 + i) % capacity];
	ret = md1_ccci_boot_event(ccci, length, hs1_payload_size, event);
	if (!ret)
		*next = (read + aligned + 16) % capacity;
	return ret;
}
#endif
