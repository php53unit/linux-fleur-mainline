#include <linux/wait.h>

static int run174(void)
{
	DECLARE_WAIT_QUEUE_HEAD(queue);
	const unsigned long mask = 0xfb003;
	u32 i;

	/* В отличие от потока драйвера, стенд не ждёт отсутствующее событие
	 * бессрочно. Положительный результат означает готовое условие.
	 */
	for (i = 0; i < 32; i++) {
		unsigned long flags = BIT(i);
		long ready = wait_event_interruptible_timeout(queue, READ_ONCE(flags) & mask, 1);

		if (ready < 0)
			return ready;
		printk(KERN_INFO "V174_BIT %u %u\n", i, ready > 0);
	}

	for (i = 0; i < 64; i++) {
		unsigned long flags = BIT(1) | BIT(19);
		u32 action = 0;

		/* Первый проход забирает IRQ. Второго wake_up в тесте нет. */
		test_and_clear_bit(1, &flags);
		if (i & 1)
			clear_bit(19, &flags);
		if (i & 2)
			set_bit(15, &flags);
		if (i & 4)
			set_bit(0, &flags);
		if (i & 8)
			set_bit(2, &flags);
		if (test_bit(0, &flags) || (i & 16)) {
			action = 1;
		} else {
			long ready = wait_event_interruptible_timeout(queue, READ_ONCE(flags) & mask, 1);

			if (ready < 0)
				return ready;
			if (ready && (i & 32) && flags == BIT(15)) {
				clear_bit(15, &flags);
				action = 2;
			} else if (ready) {
				action = test_and_clear_bit(19, &flags) ? 3 : 4;
			}
		}
		printk(KERN_INFO "V174_NEXT %u %u %lx\n", i, action, flags);
	}
	return 0;
}
