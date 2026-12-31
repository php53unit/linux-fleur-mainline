static int run217(void)
{
	unsigned int i;

	for (i = 0; i < 16; i++) {
		bool d3 = i & 1, budget = i & 2, pending = i & 4, enable = i & 8;
		u32 reads = 0, result = 0;

		/* Владение у драйвера. Проверка D3 предшествует проверке лимита. */
		if (d3)
			result = 0xc0010011;
		else if (budget) {
			reads++;
			if (!pending)
				result = 0xc0010013;
		}
		/* Запрос в wlanIST не гарантирует включения на устройстве. */
		printk(KERN_INFO "V217_D3 %u %u %08x %u\n", i, reads, result, enable);
	}
	return 0;
}
