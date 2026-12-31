static int run216(void)
{
	static const u32 limits[] = { 0, 1, 32 };
	static const u32 available[] = { 0, 1, 2, 31, 32, 33 };
	unsigned int i, j;

	for (i = 0; i < ARRAY_SIZE(limits); i++) {
		for (j = 0; j < ARRAY_SIZE(available); j++) {
			u32 left = available[j], reads = 0, handled = 0, result = 0;

			/* Один ненулевой статус на итерацию. При исчерпании
			 * лимита дополнительное чтение не выполняется. */
			while (handled < limits[i]) {
				reads++;
				if (!left) {
					if (!handled)
						result = 0xc0010013;
					break;
				}
				left--;
				handled++;
			}
			printk(KERN_INFO "V216_IST %u %u %u %u %u %08x\n",
			       limits[i], available[j], reads, handled, left, result);
		}
	}
	return 0;
}
