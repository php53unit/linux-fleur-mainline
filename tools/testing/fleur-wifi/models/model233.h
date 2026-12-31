static int run233(void)
{
	static const int results[][2] = {
		{ 0, 0x6635 }, { -EIO, 0x6631 }, { 0x6635, 0x6631 },
		{ 0x6631, 0x6635 }, { 0xffff, 0x6635 }, { -EIO, 0 },
	};
	unsigned int i, j;

	for (i = 0; i < ARRAY_SIZE(results); i++) {
		u32 cached = 0, calls = 0;

		for (j = 0; j < 2; j++) {
			/* При ненулевом кэше следующий результат не запрашивается. */
			if (!cached) {
				int id = results[i][j];

				calls++;
				if (id > 0)
					cached = id;
			}
			printk(KERN_INFO "V233_ADIE %u %u %u %x %u\n", i, j, calls,
			       cached, (unsigned int)suffix230(NULL, cached));
		}
	}
	return 0;
}
