static int run158(void)
{
	u32 i;

	for (i = 0; i < 256; i++) {
		struct systracker_entry_t first, last;
		bool alias = i & 1, enabled = i & 2, timeout = i & 4;
		bool changed = i & 8, lastbus = i & 16, fresh = i & 32;
		bool timers = i & 64, read_ok = i & 128;
		bool consistent, observed;

		/* Два снимка обрамляют проверку таймеров. Изменение настройки
		 * между снимками не позволяет связать событие с одним режимом.
		 */
		infra157 = alias ? 0x10208000 : 0x100012fc;
		status157 = fresh ? 0 : BUS_DBG_CON_IRQ_AW_STA0;
		control157 = enabled ? 0x6007 : 0;
		save153(&first, sample157);
		if (changed)
			control157 ^= BUS_DBG_CON_BUS_DBG_EN;
		if (timeout)
			status157 |= BUS_DBG_CON_IRQ_AW_STA1;
		save153(&last, sample157);
		consistent = read_ok && !alias && timers &&
			first.dbg_con_infra == 0x6007 && last.dbg_con_infra == 0x6007;
		/* Сигнал LastBus относится к другому блоку. Новый статус
		 * свидетельствует о событии, но не о работе после фиксации.
		 */
		observed = consistent && !(first.dbg_con & BUS_DBG_CON_TIMEOUT) &&
			(last.dbg_con & BUS_DBG_CON_TIMEOUT);
		printk(KERN_INFO "V158_AO %u %u %u %u %x %x\n", i, lastbus,
		       consistent, observed, first.dbg_con_infra, last.dbg_con_infra);
	}
	return 0;
}
