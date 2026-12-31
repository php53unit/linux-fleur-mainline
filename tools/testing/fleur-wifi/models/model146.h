/* Ветка отключения из ELF Xiaomi. Маска не очищает ранее принятый статус. */
static u32 mask146(u32 reg, u32 groups)
{
	if (groups & 1)
		reg &= ~BIT(29);
	if (groups & 2)
		reg &= 0xff00000c;
	return reg;
}

static int run146(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		struct ser142 s = { .enabled = true };
		bool requested = i & BIT(2), fw_own = i & BIT(3);
		bool failed = i & BIT(4), closing = i & BIT(5);
		bool queued = i & BIT(6), fenced = i & BIT(7);
		u32 reg = mask146(~0U, i & 3);
		bool processed = !fw_own;
		bool enabled = false;

		/* Проверка и включение сериализованы с закрытием. Барьер
		 * означает подтверждённое завершение старого поколения.
		 */
		if (!closing && fenced) {
			enabled = requested;
			if (processed && !failed && !queued && (reg & BIT(29)))
				step142(&s, BIT(2));
		}
		printk(KERN_INFO "V146_IST %u %08x %u %u %u %u %u\n",
		       i, reg, processed, requested, enabled, s.ack, s.timer);
	}
	return 0;
}
