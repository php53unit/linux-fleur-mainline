static u32 con155, record155, mode155, writes155, reads155, retained155;

static u32 get155(void)
{
	reads155++;
	return con155;
}

static void put155(u32 word)
{
	static const u32 command[] = {
		BUS_DBG_CON_SW_RST, BUS_DBG_CON_IRQ_CLR, BUS_DBG_CON_TIMEOUT_CLR
	};

	if (writes155 >= ARRAY_SIZE(command) || reads155 != writes155 + 1 ||
	    word != (con155 | command[writes155])) {
		writes155 = 99;
		return;
	}
	/* Неизвестно, какая команда аннулирует запись. Последний
	 * вариант сохраняет данные даже после очистки статуса.
	 */
	if (writes155 == mode155)
		record155 = 0;
	if (record155)
		retained155 |= BIT(writes155);
	if (++writes155 == 3)
		con155 &= ~BUS_DBG_CON_TIMEOUT;
	else
		con155 ^= BIT(0);
}

static u32 sample155(u32 offset)
{
	if (offset == 0)
		return con155;
	return offset == 0x200 ? record155 : 0;
}

static int run155(void)
{
	struct systracker_entry_t t;
	u32 i;

	for (i = 0; i < 256; i++) {
		con155 = ((i & 3) << 8) | ((i & 12) << 18);
		mode155 = (i >> 4) & 3;
		record155 = 0x55;
		reads155 = writes155 = retained155 = 0;
		save153(&t, sample155);
		reset155(get155, put155);
		if (writes155 != 3 || reads155 != 3)
			return -EINVAL;
		/* Новый save_entry заменяет единственную сохранённую копию. */
		if (i & 64) {
			con155 = BUS_DBG_CON_IRQ_AW_STA1;
			record155 = 0x66;
		}
		if (i & 128)
			save153(&t, sample155);
		printk(KERN_INFO "V155_RST %u %x %x %u %x %x %u\n", i, t.dbg_con,
		       t.aw_track_l[0], !!(t.dbg_con & BUS_DBG_CON_TIMEOUT),
		       con155, record155, retained155);
	}
	/* Между save_entry и чтением статуса IRQ может появиться второй бит. */
	for (i = 0; i < 16; i++) {
		con155 = (i & 1 ? BIT(9) : 0) | (i & 2 ? BIT(21) : 0);
		save153(&t, sample155);
		con155 |= (i & 4 ? BIT(9) : 0) | (i & 8 ? BIT(21) : 0);
		printk(KERN_INFO "V155_IRQ %u %x %x %u\n", i, t.dbg_con, con155,
		       !!(con155 & (BUS_DBG_CON_IRQ_AW_STA0 | BUS_DBG_CON_IRQ_AW_STA1)));
	}
	return 0;
}
