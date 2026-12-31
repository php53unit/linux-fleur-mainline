/* Состояние AXI задаёт стенд. Виден только программный счётчик HIF. */
static int run150(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		struct trace135 dma = { .mask = 10, .busy = i & 1 ? 101 : 0 };
		u32 hif = 0;
		bool mapped = i & 2, clear = i & 4, frozen = i & 8;
		bool read_pending = i & 16, write_pending = i & 32;
		bool valid = i & 64, stable = i & 128;
		bool idle, candidate, allow;

		/* Обе ветви поиска адреса сходятся перед инкрементом.
		 * Переменная mapped отражает только результат поиска.
		 */
		hif++;
		if (clear)
			hif = 0;
		idle = idle135(&dma, 100, 1000);
		candidate = frozen && idle && stable && !hif;
		allow = frozen && idle && stable && valid &&
			!read_pending && !write_pending;
		printk(KERN_INFO "V150_AXI %u %u %u %u %u %u\n",
		       i, mapped, hif, idle, candidate, allow);
	}
	return 0;
}
