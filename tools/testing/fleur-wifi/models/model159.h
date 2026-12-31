/* Изменение слова не доказывает, что оно является счётчиком.
 * Сравниваем соседние снимки, чтобы заметить возврат к исходному значению.
 */
struct snapshot159 {
	u32 words[3], control, status;
	bool valid;
};

static int changes159(const struct snapshot159 *s)
{
	u32 i, j, mask = 0;

	for (i = 0; i < 3; i++) {
		if (!s[i].valid || s[i].control != 0x6007 ||
		    (s[i].status & BUS_DBG_CON_TIMEOUT))
			return -EAGAIN;
		if (i)
			for (j = 0; j < ARRAY_SIZE(offsets159); j++)
				if (s[i].words[j] != s[i - 1].words[j])
					mask |= BIT(j);
	}
	return mask;
}

static int run159(void)
{
	u32 i, j;

	for (i = 0; i < 256; i++) {
		struct snapshot159 s[3] = {};

		for (j = 0; j < ARRAY_SIZE(s); j++) {
			s[j].valid = true;
			s[j].control = 0x6007;
			s[j].words[0] = ~0U;
		}
		if (i & 1)
			s[1].words[0] = 0;
		if (i & 2)
			s[2].words[1] = 1;
		if (i & 4)
			s[1].words[2] = BIT(31);
		if (i & 8)
			s[1].valid = false;
		if (i & 16)
			s[1].control ^= BUS_DBG_CON_BUS_DBG_EN;
		if (i & 32)
			s[2].status = BUS_DBG_CON_IRQ_AW_STA1;
		if (i & 64)
			s[0].status = BUS_DBG_CON_IRQ_AR_STA0;
		/* Бит 7 задаёт скрытое состояние трекера для сравнения пар.
		 * Оно недоступно наблюдателю и не влияет на снимки.
		 */
		printk(KERN_INFO "V159_OBS %u %u %d\n", i, i >> 7, changes159(s));
	}
	for (i = 0; i < ARRAY_SIZE(offsets159); i++)
		printk(KERN_INFO "V159_REG %u %x\n", i, 0x10208000 + offsets159[i]);
	return 0;
}
