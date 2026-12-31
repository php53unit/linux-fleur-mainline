static int run165(void)
{
	u32 i;

	for (i = 0; i < 32; i++) {
		bool resetting = i & 1, special = i & 2, callback = i & 4;
		bool queued = false;
		u32 mask = i & 16 ? 0x80000001 : 0;
		u32 trace = 1;

		/* Цифры фиксируют порядок вызовов. Реальный сброс не запускаем. */
		if (!resetting) {
			mask |= 0x3e;
			trace = trace * 10 + 2;
			if (special && callback)
				trace = trace * 10 + 3;
			trace = trace * 10 + 4;
			queued = i & 8;
		}
		/* Возврат glResetTrigger одинаков даже без новой работы. */
		printk(KERN_INFO "V165_RESET %u %x %u %u 1\n", i, mask, trace, queued);
	}
	return 0;
}
