#include <linux/bitops.h>

static int run223(void)
{
	static const char * const order[] = {
		"MSC", "MCS", "SMC", "SCM", "CMS", "CSM",
		"MS", "SM", "MPS", "SPM", "PMS", "PSM"
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(order); i++) {
		unsigned long flags = 0;
		const char *p;
		bool main = false, stop = false;

		/* Перебираем порядки атомарных операций, без предположения
		 * о достижимости всех вариантов при удержании семафоров. */
		set_bit(2, &flags);
		for (p = order[i]; *p; p++) {
			switch (*p) {
			case 'M': main = test_and_clear_bit(2, &flags); break;
			case 'S': stop = test_and_clear_bit(2, &flags); break;
			case 'C': clear_bit(2, &flags); break;
			case 'P': set_bit(2, &flags); break;
			}
		}
		printk(KERN_INFO "V223_BIT %s %u %u\n", order[i], main, stop);
	}
	return 0;
}
