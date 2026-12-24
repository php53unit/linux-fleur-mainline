static int run231(void)
{
	static const struct {
		char *value;
		int length;
		const char *initial;
	} cases[] = {
		{ NULL, 0, NULL }, { "", 0, NULL }, { "", 1, NULL },
		{ "a", 2, NULL }, { "a", 1, NULL }, { "a", 1, "" },
		{ NULL, 0, "x" }, { "abc", 4, NULL },
	};
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		/* Локальный узел не добавляется в дерево гостя. */
		struct property prop = {
			.name = "flavor_bin", .value = cases[i].value,
			.length = cases[i].length,
		};
		struct device_node node = { .properties = prop.value ? &prop : NULL };
		const char *field = cases[i].initial;
		int ret = of_property_read_string(&node, "flavor_bin", &field);

		printk(KERN_INFO "V231_DT %u %d %u %u %u\n", i, ret, !!field,
		       (unsigned int)suffix230(field, 0x6635),
		       (unsigned int)suffix230(field, 0x6631));
	}
	return 0;
}
