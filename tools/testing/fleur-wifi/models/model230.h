static char suffix230(const char *field, u32 adie)
{
	return field ? field[0] : (adie == 0x6635 ? 'a' : 0);
}

static int run230(void)
{
	static const struct {
		const char *field;
		u32 adie;
	} cases[] = {
		{ NULL, 0x6635 }, { NULL, 0x6631 }, { NULL, 0 },
		{ "", 0x6635 }, { "a", 0x6631 }, { "x", 0x6635 },
	};
	struct device *dev = root_device_register("fleur-lab230");
	unsigned int i;

	if (IS_ERR(dev))
		return PTR_ERR(dev);
	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		const struct firmware *fw;
		const char *field = cases[i].field;
		char suffix = suffix230(field, cases[i].adie);
		size_t size = 0;
		int ret = -EINVAL;

		/* Только два синтетических файла. Не подставляем произвольный
		 * байт из поля адаптера в путь к файлу. */
		if (!suffix || suffix == 'a') {
			ret = request_firmware_direct(&fw, suffix ? "fleur-lab229/2a" :
						      "fleur-lab229/2", dev);
			if (!ret) {
				size = fw->size;
				ret = layout228(fw->data, size);
				release_firmware(fw);
			}
		}
		printk(KERN_INFO "V230_FLAVOR %u %u %u %zu %d\n", i, !field,
		       (unsigned int)suffix, size, ret);
	}
	root_device_unregister(dev);
	return 0;
}
