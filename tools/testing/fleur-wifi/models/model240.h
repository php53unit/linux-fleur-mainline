static int check240(u32 window, u32 addr1, u32 len1, u32 addr2, u32 len2)
{
	u32 a = addr1 & 0xffffff, b = addr2 & 0xffffff;

	/* Проверяем уже замаскированные смещения, не складывая их
	 * с непроверенными длинами. Окно задаётся в байтах. */
	if (!len1 || !len2 || a > window || b > window ||
	    len1 > window - a || len2 > window - b)
		return -ERANGE;
	if (a < b + len2 && b < a + len1)
		return -EINVAL;
	return 0;
}

static int run240(void)
{
	unsigned int i, j;

	for (i = 0; i < ARRAY_SIZE(sizes228); i++) {
		u32 first = sizes228[i][3], last = sizes228[i][4];
		u32 limit = 0x386000 + last;

		for (j = 0; j < 8; j++) {
			u32 window = limit, addr = 0xf0386000, len = last;

			switch (j) {
			case 1: window--; break;
			case 2: window = 0; break;
			case 3: addr = 0xf02f0000 + first; break;
			case 4: addr = 0xf02f0000 + first - 1; break;
			case 5: addr = 0xe02f0000; break;
			case 6: len = U32_MAX; break;
			case 7: len = 0; break;
			}
			printk(KERN_INFO "V240_EMI %u %u %u %d\n", i, j, limit,
			       check240(window, 0xf02f0000, first, addr, len));
		}
	}
	return 0;
}
