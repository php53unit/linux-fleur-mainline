/* Снимок LastBus сохраняем целиком. Раскладка полей не подтверждена,
 * поэтому ID извлекаем только из записи AW SysTracker.
 */
static int run161(void)
{
	u32 i, j;
	u32 words[LB160_NUM_INFRASYS_MON] = {};

	for (i = 0; i < ARRAY_SIZE(words); i++) {
		const u32 values[] = {0, 0xffff, 0x10000, 0x80000029 + (i << 6)};

		for (j = 0; j < ARRAY_SIZE(values); j++) {
			words[i] = values[j];
			printk(KERN_INFO "V161_RAW %u %04x %08x\n", i, words[i], words[i]);
		}
	}

	for (i = 0; i < 256; i++) {
		u32 infra = i & 1, peri = (i >> 1) & 1;
		u32 status = i & 4 ? BUS_DBG_CON_IRQ_AW_STA0 : BUS_DBG_CON_IRQ_AR_STA0;
		u32 aw = (i & 8 ? BIT(22) : 0) | (i & 16 ? 0x29 : 0x19) << 8;
		u32 id = AW152_ID(aw);
		bool fresh = i & 32, stable = i & 64;
		bool pair = infra && fresh && stable && AW152_VALID(aw) &&
			(status & (BUS_DBG_CON_IRQ_AW_STA0 | BUS_DBG_CON_IRQ_AW_STA1));
		u32 candidates = 0;

		/* Только проверка гипотезы об усечении TOPAXI из v152.
		 * Последний бит номера задаёт скрытую связь событий.
		 */
		if (pair) {
			candidates = conn151(top151, ARRAY_SIZE(top151), id);
			candidates += conn151(top151, ARRAY_SIZE(top151), id | BIT(13));
		}
		printk(KERN_INFO "V161_PAIR %u %u %u %u %u\n", i,
		       dump160(infra, peri, true), pair, candidates, i >> 7);
	}
	return 0;
}
