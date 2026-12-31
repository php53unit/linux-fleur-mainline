static int run162(void)
{
	u32 i;

	for (i = 0; i < 32; i++) {
		bool matched = i & 1;
		bool infra = matched && (i & 2);
		bool peri = infra && (i & 4);
		int probe = !matched ? -ENODEV : peri ? 0 : -ENOMEM;
		int dump = -1;

		/* Даже тайм-аут одного блока требует обоих отображений.
		 * -ENODEV обозначает отсутствие вызова probe только в модели.
		 */
		if (infra && peri)
			dump = dump160((i >> 3) & 1, i >> 4, true);
		printk(KERN_INFO "V162_PROBE %u %d %d\n", i, probe, dump);
	}
	return 0;
}
