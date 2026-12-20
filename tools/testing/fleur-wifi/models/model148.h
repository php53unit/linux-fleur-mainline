/* Две гипотезы для события при выключенном локальном разрешении:
 * статус сохраняется либо событие отбрасывается до фиксации.
 */
static int run148(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		bool pdma = i & BIT(0), local_off = i & BIT(1);
		bool latch = i & BIT(2), during = i & BIT(3);
		bool normal = i & BIT(4), fenced = i & BIT(5);
		bool late = i & BIT(6), closing = i & BIT(7);
		u32 group = mask146(BIT(29), pdma ? 0 : 3);
		u32 ena = local_off ? 0 : SER147;
		u32 status = 0;
		bool irq, reopen;
		struct ser142 s = { .enabled = true };

		if (during && (latch || (ena & ERROR_DETECT_STOP_PDMA)))
			status = ERROR_DETECT_STOP_PDMA;
		irq = group && (status & ena);

		/* При закрытой линии хоста проверяем статус перед открытием.
		 * MCU_NORMAL сам по себе не подтверждает смену поколения.
		 */
		reopen = normal && fenced && !closing && !status;
		if (reopen) {
			ena = SER147;
			group = BIT(29);
			if (late)
				status |= ERROR_DETECT_STOP_PDMA;
			if (group && (status & ena))
				step142(&s, status);
		}
		printk(KERN_INFO "V148_MCU %u %u %u %x %u %u\n",
		       i, irq, reopen, status, s.ack, s.timer);
	}
	return 0;
}
