/* Физические адреса здесь только числа. save153 передаёт условные
 * смещения 0 и 0x1000 для двух отдельных ресурсов стенда.
 */
static u32 infra157, status157, control157;

static u32 sample157(u32 offset)
{
	if (offset == 0x1000)
		return infra157 == 0x10208000 ? status157 : control157;
	return offset ? 0 : status157;
}

static int run157(void)
{
	u32 i;

	for (i = 0; i < 128; i++) {
		struct systracker_entry_t t = {};
		bool base = i & 1, ao = i & 2, property = i & 4;
		int err = 0;

		infra157 = 0;
		if (!base)
			err = -ENOMEM;
		else if (!ao)
			infra157 = 0x10208000;
		else if (!property)
			err = -ENODEV;
		else
			infra157 = 0x10001000 + 0x2fc;

		n128 = 0;
		if (!err) {
			status157 = i & 8 ? BUS_DBG_CON_SW_RST_DN : 0;
			control157 = i & 16 ? BUS_DBG_CON_IRQ_WP_EN : 0;
			save153(&t, sample157);
			config128.enable_irq = !!(i & 32);
			config128.enable_timeout = !!(i & 64);
			config128.enable_slave_err = 1;
			config128.timeout_ms = 100;
			config128.timeout2_ms = 2000;
			systracker_enable_default();
			if (n128 != 3)
				return -EINVAL;
		}
		printk(KERN_INFO "V157_MAP %u %d %x %x %x %x\n", i, err, infra157,
		       t.dbg_con, t.dbg_con_infra, n128 ? reg128[2] : 0);
	}
	return 0;
}
