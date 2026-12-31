#define SER147 (ERROR_DETECT_STOP_PDMA | ERROR_DETECT_RESET_DONE | \
		ERROR_DETECT_RECOVERY_DONE | ERROR_DETECT_MCU_NORMAL_STATE)

/* Гипотеза W1C без одновременной аппаратной установки в такт записи. */
static u32 pending147(u32 snapshot, u32 arrived, bool full)
{
	u32 ack = snapshot & SER147;

	if (full && ack)
		ack = SER147;
	return (snapshot | arrived) & ~ack;
}

static int run147(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		/* Контрольные биты вне SER должны сохраниться. */
		u32 snapshot = BIT(24) | ((i & 15) << 2);
		u32 arrived = BIT(1) | ((i >> 4) << 2);

		printk(KERN_INFO "V147_W1C %u %x %x\n", i,
		       pending147(snapshot, arrived, true),
		       pending147(snapshot, arrived, false));
	}
	for (i = 0; i < 64; i++) {
		bool fenced = i & BIT(0), closing = i & BIT(1);
		bool read_ok = i & BIT(2), write_ok = i & BIT(3);
		u32 status = ERROR_DETECT_STOP_PDMA;
		bool enabled = false;

		/* Очистка только при остановленном источнике старых событий.
		 * Ошибка доступа или ненулевое чтение блокирует открытие.
		 */
		if (fenced && !closing && read_ok && write_ok) {
			status = pending147(status, 0, false);
			if (i & BIT(4))
				status |= ERROR_DETECT_RESET_DONE;
			enabled = !(status & SER147);
			/* Контрпример при нарушении гарантии со стороны MCU. */
			if (i & BIT(5))
				status |= ERROR_DETECT_STOP_PDMA;
		}
		printk(KERN_INFO "V147_GATE %u %u %x\n", i, enabled, status);
	}
	return 0;
}
