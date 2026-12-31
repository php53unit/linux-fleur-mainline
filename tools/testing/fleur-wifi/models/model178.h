static int run178(void)
{
	const u32 ticks[] = {2499, 2500, 2501};
	const u32 start = 0xffffff00;
	u32 i;

	for (i = 0; i < 192; i++) {
		u32 word = (i & 3) << 1, requests = 0;
		u32 now = start + ticks[i / 64];
		bool removed = i & 4, bus_error = i & 8, own = i & 16;
		bool valid = !(i & 32);
		u32 action, reason = 0;

		/* Локальное слово перед чтением равно нулю. В сценарии отказа
		 * моделируем только случай, когда оно осталось нетронутым. */
		if (off133(valid ? word : 0, own, &requests)) {
			action = 0;
		} else if (removed || bus_error) {
			action = 1;
		} else if ((s32)(now - start - 2500) >= 0) {
			action = 2;
			reason = 17;
		} else {
			action = 3;
		}
		printk(KERN_INFO "V178_POLL %u %u %u %u %u\n", i, action, requests,
		       reason, valid && !removed && !bus_error && !word);
	}
	return 0;
}
