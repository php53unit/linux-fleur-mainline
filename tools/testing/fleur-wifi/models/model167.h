static int run167(void)
{
	static const u32 initial[] = {0, 1, U32_MAX - 1, U32_MAX};
	struct chip166 chip = {};
	struct adapter166 adapter = { .chip_info = &chip };
	u32 i;

	for (i = 0; i < 16; i++) {
		u32 count = initial[i & 3], carry = 0, reason = 0;

		adapter.trace = 0;
		chip.dumpwfsyscpupcr = i & 4 ? record166 : NULL;
		/* При подавлении журнала этот блок целиком пропускается. */
		if (i & 8) {
			if (chip.dumpwfsyscpupcr)
				chip.dumpwfsyscpupcr(&adapter);
			/* В модуле B.CS пропускает сброс при переносе из бита 31. */
			asm volatile("adds %w0, %w0, #1\n\tcset %w1, cs"
				     : "+r"(count), "=r"(carry) : : "cc");
			if (!carry)
				reason = 2;
		}
		printk(KERN_INFO "V167_OWN %u %u %u %u\n", i, adapter.trace, count, reason);
	}
	return 0;
}
