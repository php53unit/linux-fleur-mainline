static int run170(void)
{
	const u32 words[] = {0xf, 0x13, 0x1000f, 0xdeadfeed};
	u32 i;

	for (i = 0; i < 256; i++) {
		u32 tx[5] = {1, 2, 3, 4, 5};
		u32 mask = (i & 16 ? 0x80000001 : 0);
		u32 queries = 0, write = 0, j, sum = 0;
		bool acquired = i & 32, downloaded = i & 64, has_reinit = i & 128;
		u32 reinit = 0;

		/* В исходной таблице soc2_1x1 нет asicWfdmaReInit.
		 * Проверка dummy не зависит от признака загрузки прошивки.
		 */
		if (acquired && downloaded && has_reinit)
			reinit++;
		if (acquired && words[i & 3] == 0xf) {
			for (j = 0; j < ARRAY_SIZE(tx); j++)
				tx[j] = 0;
			for (j = 2; j > 0; j--) {
				queries = queries * 10 + j;
				if (i & BIT(j + 1))
					mask |= BIT(j - 1);
			}
			write = 0x13;
		}
		for (j = 0; j < ARRAY_SIZE(tx); j++)
			sum += tx[j];
		printk(KERN_INFO "V170_WAKE %u %u %u %x %x %u\n", i, sum, queries,
		       mask, write, reinit);
	}
	return 0;
}
