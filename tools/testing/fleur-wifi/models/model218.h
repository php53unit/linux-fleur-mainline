static int run218(void)
{
	unsigned int i;

	for (i = 0; i < 8; i++) {
		u32 state = i & 1 ? 3 : 0;
		u32 target = i & 2 ? 3 : 0;
		bool setter = i & 4;

		/* Обе заглушки nicpm возвращают успех без записи.
		 * Только прямой вызов setter меняет поле в этом опыте. */
		if (setter)
			state = target;
		printk(KERN_INFO "V218_ACPI %u %u %u %u\n",
		       i, target, state, state == 3);
	}
	return 0;
}
