struct stop179 {
	bool allowed, cr4;
	u32 result, observed, trace;
};

#include "extract179.h"

static int run179(void)
{
	u32 i;

	for (i = 0; i < 64; i++) {
		struct stop179 a = {
			.allowed = stop133(i & 1, !!(i & 2), i & 4),
			.cr4 = true,
			.result = i & 8 ? 0xc0000001 : 0,
			.observed = U32_MAX,
		};
		u32 status = adapter179(&a);

		/* На исследованной ветви wlanRemove результат LP OWN
		 * передаётся только в журнал. IRQ на стенде не освобождаем. */
		if (i & 16)
			a.trace = a.trace * 10 + 5;
		a.trace = a.trace * 10 + 6;
		printk(KERN_INFO "V179_STOP %u %u %x %x %u %d\n", i, a.trace,
		       a.observed, status, a.cr4, i & 16 ? !!(i & 32) : -1);
	}
	return 0;
}
