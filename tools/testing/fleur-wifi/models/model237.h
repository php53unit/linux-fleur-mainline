static int run237(void)
{
	static const u8 table[][4] = { { 0, 0, 10, 1 }, { 0 } };
	static const u8 versions[][3] = {
		{ 0, 0, 10 }, { 255, 0, 0 }, { 0, 1, 10 }, { 0, 0, 0 },
	};
	unsigned int i, j;

	for (i = 0; i < ARRAY_SIZE(versions); i++) {
		unsigned int row = 0;
		bool matched = false;

		for (; row < ARRAY_SIZE(table); row++) {
			/* Нулевая строка завершает поиск до сравнения с версией. */
			if (!(table[row][0] | table[row][1] | table[row][2])) {
				if (row)
					row--;
				break;
			}
			if (!memcmp(versions[i], table[row], 3)) {
				matched = true;
				break;
			}
		}
		if (row == ARRAY_SIZE(table))
			return -EINVAL;
		for (j = 0; j < 2; j++) {
			char file[64];
			char flavor[2] = { suffix230(NULL, j ? 0x6635 : 0x6631), 0 };

			snprintf(file, sizeof(file), "%s_%u%s_%u.bin",
				 "WIFI_RAM_CODE_soc2_2", 2U, flavor, table[row][3]);
			printk(KERN_INFO "V237_ECO %u %u %s\n", i, matched, file);
		}
	}
	return 0;
}
