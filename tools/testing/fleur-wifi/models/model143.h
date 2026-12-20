#include "extract143.h"

static int run143(void)
{
	u32 mask;

	for (mask = 0; mask < 32; mask++) {
		struct ser142 s = { .enabled = true };
		u32 visited;

		step142(&s, BIT(2));
		/* Передаём результат проверок повторного использования в путь RESET_DONE. */
		s.fail = !reuse143(mask, &visited);
		step142(&s, BIT(3));
		printk(KERN_INFO "V143_REUSE %u %u %u %u %u %u\n",
		       mask, visited, s.fail, s.trace, s.state, s.ack);
	}
	return 0;
}
