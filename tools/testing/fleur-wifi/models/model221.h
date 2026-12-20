#include <linux/completion.h>

static int run221(void)
{
	static const u32 statuses[] = { 0, 0xc0000001, 0x103 };
	unsigned int i;

	for (i = 0; i < 12; i++) {
		DECLARE_COMPLETION_ONSTACK(done);
		bool excluded = i & 1, check_timer = false, started = false;
		unsigned int tokens = 0;

		if (i & 2)
			complete(&done);
		if (statuses[i / 4] == 0x103) {
			check_timer = true;
			started = !excluded;
		} else if (!completion_done(&done)) {
			complete(&done);
		}
		/* Потребляем все сигналы, чтобы заметить повторный complete. */
		while (try_wait_for_completion(&done))
			tokens++;
		printk(KERN_INFO "V221_OID %u %u %u %u\n", i, check_timer,
		       started, tokens);
	}
	return 0;
}
