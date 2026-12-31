static int run235(void)
{
	static const unsigned int busy[] = { 0, 9, 10 };
	unsigned int i, j, k;

	for (i = 0; i < ARRAY_SIZE(busy); i++) {
		for (j = 0; j < ARRAY_SIZE(busy); j++) {
			for (k = 0; k < 4; k++) {
				u32 target = k & 1 ? 0x6635 : 0x6631;
				u32 other = target ^ 4;
				u32 word = k & 2 ? (other << 16) | target :
						   (target << 16) | other;
				unsigned int before = 0, after = 0;
				bool match;

				/* Десять занятых чтений оставляют готовность неизвестной. */
				while (before < 10 && before < busy[i])
					before++;
				while (after < 10 && after < busy[j])
					after++;
				match = (word >> 16) == target;
				printk(KERN_INFO "V235_SPI %u %u %u %u %u\n",
				       busy[i], busy[j], k, match,
				       match && before < 10 && after < 10);
			}
		}
	}
	return 0;
}
