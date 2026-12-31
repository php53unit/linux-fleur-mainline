static u32 reads153, cut153;
static bool fixed153;

static u32 sample153(u32 offset)
{
	/* Маркер поколения меняется после cut153 чтений. Условная
	 * аппаратная фиксация удерживает первый банк на весь снимок.
	 */
	bool newer = !fixed153 && reads153 >= cut153;

	reads153++;
	if (offset == 0x20)
		return newer ? BIT(7) : BIT(6);
	return offset | (newer ? BIT(16) : 0);
}

static int run153(void)
{
	struct systracker_entry_t t;
	u32 i;

	for (i = 0; i < 108; i++) {
		reads153 = 0;
		cut153 = i % 54;
		fixed153 = i >= 54;
		save153(&t, sample153);
		printk(KERN_INFO "V153_SNAP %u %u %x %x %x %x %x\n",
		       i, reads153, t.dbg_con, t.aw_trans_tid[7],
		       t.w_track_data6, t.w_track_data7, t.w_track_data_valid);
	}
	for (i = 0; i < 64; i++) {
		u32 flags = (i & 3) << 6;
		bool bvalid = i & 4, bready = i & 8;
		u32 resp = i >> 4;

		/* Независимый канал B одной обычной записи с известным ID.
		 * Сигналы B задаёт стенд, они не извлечены из SysTracker.
		 */
		printk(KERN_INFO "V153_B %u %u %u %u %u\n", i,
		       !!(flags & BIT(6)), !!(flags & BIT(7)),
		       bvalid && bready, bvalid && bready && !resp);
	}
	return 0;
}
