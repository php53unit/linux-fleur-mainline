#include <linux/completion.h>

static int run224(void)
{
	const u32 failure = 0xc0000001, pending = 0x103;
	unsigned int i;

	for (i = 0; i < 6; i++) {
		DECLARE_COMPLETION_ONSTACK(oid);
		u32 status = failure, reply = failure, result = failure;
		bool woke;

		/* В опыте 1 ответ уже был записан до инициализации полей.
		 * Сигнал остаётся, но его статус заменён начальной ошибкой. */
		if (i == 1)
			complete(&oid);
		if (i != 2)
			status = pending;
		if (i >= 2) {
			/* В опытах 2–4 ответ старый, в опыте 5 текущий. */
			reply = i == 4 ? 0xc0010011 : 0;
			complete(&oid);
		}
		woke = wait_for_completion_timeout(&oid, 1) != 0;
		if (woke)
			result = status == pending ? reply : status;
		printk(KERN_INFO "V224_OID %u %u %08x\n", i, woke, result);
	}
	return 0;
}
