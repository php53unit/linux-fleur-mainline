/* В штатном ELF fgIsPowerOff проверяется только после снятия ссылки. */
static bool allow_fw176(atomic_t *refs, bool sleepy, bool fw, bool power_off,
			bool pending, bool *checked)
{
	*checked = false;
	if (!atomic_dec_and_test(refs) || !sleepy || fw)
		return false;
	*checked = !power_off;
	return power_off || !pending;
}

static int run176(void)
{
	const u32 readback[] = {0, 1, 2, 0xdeadfeed};
	u32 i;

	for (i = 0; i < 256; i++) {
		bool sleepy = i & 1, fw = i & 4, backup = true;
		bool deferred = false, checked = false;
		atomic_t refs = ATOMIC_INIT(1 + !!(i & 2));
		int result = -1;

		if (allow_fw176(&refs, sleepy, fw, i & 8, i & 16, &checked)) {
			if (i & 32) {
				deferred = true;
			} else {
				result = readback[i >> 6] & 1;
				fw = true;
				backup = false;
			}
		}
		printk(KERN_INFO "V176_FW %u %u %u %d %u %u\n", i, checked, deferred,
		       result, fw, backup);
	}
	return 0;
}
