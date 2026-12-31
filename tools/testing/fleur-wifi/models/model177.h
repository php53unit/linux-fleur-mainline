static int run177(void)
{
	u32 i;

	for (i = 0; i < 128; i++) {
		atomic_t refs = ATOMIC_INIT(1 + !!(i & 16));
		bool power_off = true, checked, allowed;

		/* Начальное состояние glSetHifInfo. До передачи владения
		 * проверка wlanCheckWifiFunc ещё не выполнялась. */
		if (i & 1)
			power_off = false;
		if (i & 2)
			power_off = true;
		allowed = allow_fw176(&refs, i & 4, i & 8, power_off, i & 32, &checked);
		printk(KERN_INFO "V177_OFF %u %u %u %u %d\n", i, power_off, checked,
		       allowed, i & 2 ? !!(i & 64) : -1);
	}
	return 0;
}
