static int run154(void)
{
	u32 i;

	for (i = 0; i < 32; i++) {
		u32 low = 0x200 + i * 8;
		u32 tid = 0x280 + i * 4;

		printk(KERN_INFO "V154_AW %u %x %x %x %u\n", i, low, low + 4,
		       tid, i < BUS_DBG_NUM_TRACKER);
	}

	for (i = 0; i < 64; i++) {
		struct systracker_entry_t t;
		u32 status = (i & 1 ? BUS_DBG_CON_IRQ_AW_STA0 : 0) |
			     (i & 2 ? BUS_DBG_CON_IRQ_AW_STA1 : 0);
		bool halt = i & 4, irq = i & 8, second_only = i & 16;
		u32 trigger = second_only ? BUS_DBG_CON_IRQ_AW_STA1 :
			(BUS_DBG_CON_IRQ_AW_STA0 | BUS_DBG_CON_IRQ_AW_STA1);

		/* Статус уже зафиксирован. Сравниваем два возможных условия
		 * удержания данных независимо от доставки IRQ.
		 */
		reads153 = 0;
		cut153 = i & 32 ? 52 : 50;
		fixed153 = halt && (status & trigger);
		save153(&t, sample153);
		printk(KERN_INFO "V154_HALT %u %u %u %x %x %x\n",
		       i, irq && status, fixed153, t.aw_trans_tid[7],
		       t.w_track_data6, t.w_track_data_valid);
	}
	return 0;
}
