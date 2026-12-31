static int run234(void)
{
	static const int replies[] = { 0x6631, 0x6635, 0, -EIO, 0xffff };
	static const int expected[] = { 0x6631, 0x6635 };
	unsigned int bins[7] = {};
	unsigned int n, i, total = 1;

	for (i = 0; i < 6; i++)
		total *= ARRAY_SIZE(replies);
	for (n = 0; n < total; n++) {
		unsigned int code = n;

		/* Шесть цифр по основанию 5 задают ответы до раннего выхода.
		 * Корзина 6 означает исчерпание всех трёх пар. */
		for (i = 0; i < 6; i++) {
			int reply = replies[code % ARRAY_SIZE(replies)];

			code /= ARRAY_SIZE(replies);
			if (reply == expected[i % 2])
				break;
		}
		bins[i]++;
	}
	for (i = 0; i < ARRAY_SIZE(bins); i++) {
		int id = i == 6 ? -1 : expected[i % 2];

		printk(KERN_INFO "V234_DETECT %u %d %u %u\n", i, id, bins[i],
		       (unsigned int)suffix230(NULL, id > 0 ? id : 0));
	}
	return 0;
}
