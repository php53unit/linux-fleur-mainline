static int run232(void)
{
	static const u32 ids[] = { 0x6635, 0x6631, 0, 0xffff };
	struct device *dev = root_device_register("fleur-lab232");
	struct device_node node = {};
	unsigned int i;

	if (IS_ERR(dev))
		return PTR_ERR(dev);
	for (i = 0; i < ARRAY_SIZE(ids); i++) {
		struct request227 req = { .layout = true };
		const char *field = NULL;
		int dt = of_property_read_string(&node, "flavor_bin", &field);
		int ret = -ENODEV;
		char suffix = suffix230(field, ids[i]);

		/* Для неизвестного ADIE не считаем пустой суффикс подтверждением
		 * выбора. Оба допуска относятся только к тестовым файлам. */
		if (dt == -EINVAL && !field && (ids[i] == 0x6635 || ids[i] == 0x6631)) {
			req.name = suffix ? "fleur-lab229/2a" : "fleur-lab229/2";
			ret = load227(dev, &req);
		}
		printk(KERN_INFO "V232_SELECT %x %d %u %d %u\n", ids[i], dt,
		       (unsigned int)suffix, ret, req.released);
	}
	root_device_unregister(dev);
	return 0;
}
