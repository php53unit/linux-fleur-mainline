static_assert(BUS_DBG_CON_SW_RST_DN == BUS_DBG_CON_IRQ_WP_EN);

static int run156(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		struct systracker_entry_t saved;
		bool trusted = i & 4, exclusive = i & 8;
		bool stale = i & 16, fault = i & 32;
		bool mismatch = i & 64, late = i & 128;
		u32 before = i & 1 ? BUS_DBG_CON_SW_RST_DN : 0;
		u32 after = i & 2 ? BUS_DBG_CON_SW_RST_DN : 0;
		u32 writes = 0;

		/* Владелец уже остановил монитор. Без исключительного доступа
		 * и достоверного чтения не изменяем даже состояние сброса.
		 */
		config128.state = n128 = 0;
		con155 = BUS_DBG_CON_IRQ_AW_STA0 | before;
		record155 = 0x55;
		save153(&saved, sample155);
		if (exclusive && !fault) {
			mode155 = reads155 = writes155 = retained155 = 0;
			reset155(get155, put155);
			if (writes155 != 3)
				return -EINVAL;
			writes = writes155;
			con155 = after | (stale ? BUS_DBG_CON_IRQ_AW_STA1 : 0);
			/* Только гипотеза о документированном переходе 0 -> 1.
			 * Два отсчёта ограничивают ожидание в модели.
			 */
			if (trusted && !before && after && !(con155 & BUS_DBG_CON_TIMEOUT)) {
				config128.enable_timeout = config128.enable_slave_err = 1;
				config128.enable_irq = 0;
				config128.timeout_ms = 100;
				config128.timeout2_ms = 2000;
				systracker_enable_default();
				if (n128 != 3 || reg128[0] != 1662500 || reg128[1] != 33250000)
					return -EINVAL;
				if (mismatch)
					reg128[2] &= ~BUS_DBG_CON_HALT_ON_EN;
				if (late)
					con155 |= BUS_DBG_CON_IRQ_AR_STA1;
				if (reg128[2] != 0x6007 || (con155 & BUS_DBG_CON_TIMEOUT)) {
					reg128[2] &= ~BUS_DBG_CON_BUS_DBG_EN;
					config128.state = 0;
				}
			}
		}
		printk(KERN_INFO "V156_ARM %u %u %u %u %x %x\n", i, writes, n128,
		       config128.state, saved.dbg_con, saved.aw_track_l[0]);
	}
	return 0;
}
