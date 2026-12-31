/* Один локальный владелец на пару регистров, без доступа к MMIO. */
static atomic_t owner124 = ATOMIC_INIT(0);

static int run124(void)
{
	static const u32 words[] = {
#include "extract124.h"
	};
	u32 i, mode;

	for (i = 0; i < ARRAY_SIZE(words); i++) {
		u32 x = words[i];

		printk(KERN_INFO "V124_WORD %u %u %u %u %u\n", i,
		       x & 255, (x >> 8) & 255, (x >> 16) & 255, x >> 24);
	}
	for (mode = 0; mode < 6; mode++) {
		u32 sel = 0x81, probe = 0x12345678, sample;
		u32 saved_sel, saved_probe, pending;
		bool busy, conflict;

		if (atomic_cmpxchg(&owner124, 0, 1))
			return -EIO;
		saved_sel = sel;
		saved_probe = probe;
		sel |= 0x4c;
		probe = 0x20101;
		/* Второй участник использует тот же протокол владения. */
		busy = atomic_cmpxchg(&owner124, 0, 2) != 0;
		if (!busy || atomic_cmpxchg(&owner124, 2, 0) != 1)
			return -EIO;
		/* Посторонние записи не подчиняются локальной блокировке. */
		if (mode == 1 || mode == 2)
			probe = 0x60501;
		if (mode == 3)
			sel ^= 2;
		if (mode == 4)
			sel ^= BIT(16);
		sample = probe;
		if (mode == 2)
			probe = 0x20101;
		conflict = (sel & 0x7e) != 0x4c || probe != 0x20101;
		if (mode == 5)
			WRITE_ONCE(probe, 0x80701);
		pending = READ_ONCE(probe);
		if (!conflict) {
			probe = saved_probe;
			sel = (sel & ~0x7eU) | (saved_sel & 0x7e);
		}
		if (atomic_cmpxchg(&owner124, 1, 0) != 1 ||
		    atomic_cmpxchg(&owner124, 0, 2) ||
		    atomic_cmpxchg(&owner124, 2, 0) != 2)
			return -EIO;
		printk(KERN_INFO "V124_LOCK %u %u %x %u %x %x %x\n",
		       mode,busy,sample,conflict,pending,sel,probe);
	}
	return 0;
}
