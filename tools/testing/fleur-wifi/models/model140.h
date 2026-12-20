struct pool140 {
	DECLARE_BITMAP(bitmap, 1536);
	u32 size;
	u64 device_base, virt_base;
};
#include "extract140.h"

static bool contiguous140(struct pool140 *p)
{
	u64 d0, d1, v0, v1;

	return alloc140(p, 0x400000, &d0, &v0) &&
	       alloc140(p, 0x200000, &d1, &v1) &&
	       d1 == d0 + 0x400000 && v1 == v0 + 0x400000;
}

struct rx140 {
	u32 active, held, base, cpu, count;
	u32 payload[16];
	bool blocked;
};

static int switch140(struct rx140 *r, u32 slot, u32 gates, u32 fault)
{
	struct pool139 p = {.pucRsvMemVirBase = 1, .u4Offset = 0x597100, .limit = 0x600000};
	u32 i, base = 0;

	/* Смежность, остановка обработчиков, остановка DMA и завершение
	 * ранее выданных транзакций задаются независимо, без вывода из ACK.
	 */
	if (r->blocked || gates != 15 || !slot || slot > 6 || (r->held & BIT(slot)))
		return -EBUSY;
	for (i = 0; i < slot; i++) {
		base = p.u4Offset;
		if (!generation139(&p, false))
			return -ENOSPC;
	}
	/* После первой попытки программирования обе пары остаются занятыми.
	 * При неопределённом результате повторный запуск запрещён.
	 */
	/* В одной паре идут 16 дескрипторов, затем 16 буферов событий. */
	for (i = 0; i < ARRAY_SIZE(r->payload); i++)
		r->payload[i] = base + 16 * 16 + i * 3840;
	if (r->payload[15] + 3840 != p.u4Offset)
		return -EINVAL;
	r->held |= BIT(slot);
	r->blocked = true;
	r->base = base;
	if (fault == 1)
		return -EIO;
	r->cpu = 15;
	if (fault == 2)
		return -EIO;
	r->count = 16;
	if (fault == 3)
		return -EIO;
	r->active = slot;
	r->blocked = false;
	return 0;
}

static int run140(void)
{
	struct pool140 p = {.size = 1536, .device_base = 0x50000000, .virt_base = 0x200000000ULL};
	struct rx140 chain = {.held = 1};
	u32 i, gates, fault, rejected = 0;

	if (PAGE_SHIFT != 12 || !contiguous140(&p))
		return -EINVAL;
	for (i = 0; i < p.size; i++) {
		bitmap_zero(p.bitmap, p.size);
		__set_bit(i, p.bitmap);
		if (!contiguous140(&p))
			rejected++;
	}
	printk(KERN_INFO "V140_POOL %u\n", rejected);
	for (i = 0; i <= 7; i++)
		for (gates = 0; gates < 16; gates++)
			for (fault = 0; fault <= 3; fault++) {
				struct rx140 r = {.held = 1};
				int rc = switch140(&r, i, gates, fault);

				if (r.blocked && switch140(&r, i == 1 ? 2 : 1, 15, 0) != -EBUSY)
					return -EIO;
				printk(KERN_INFO "V140_RX %u %u %u %d %u %u %x %u %u %u\n",
				       i, gates, fault, rc, r.active, r.held, r.base,
				       r.cpu, r.count, r.blocked);
			}
	/* Никакой автоматической выдачи старых адресов после исчерпания пула. */
	for (i = 1; i <= 6; i++) {
		u32 j, end = chain.payload[15] + 3840;

		if (switch140(&chain, i, 15, 0) || chain.base < end)
			return -EIO;
		for (j = 0; j <= i; j++)
			if (switch140(&chain, j, 15, 0) != -EBUSY)
				return -EIO;
		printk(KERN_INFO "V140_CHAIN %u %x %x %x %x\n", chain.active, chain.held,
		       chain.base, chain.payload[0], chain.payload[15]);
	}
	return 0;
}
