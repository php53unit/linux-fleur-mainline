static int run163(void)
{
	/* Смещение B/BL знаковое и отсчитывается от адреса инструкции. */
	const u32 ops[] = {0x97bf3740, 0x17bf3740, 0x94000001, 0x14000000,
			   0x15ffffff, 0x96000000, 0xd63f0120, 0x54000000};
	u32 i;

	for (i = 0; i < ARRAY_SIZE(ops); i++) {
		u32 op = ops[i];
		bool direct = (op & 0x7c000000) == 0x14000000;
		u32 target = direct ? 0x1711e6c + sign_extend32(op, 25) * 4 : 0;

		printk(KERN_INFO "V163_BRANCH %08x %u %08x\n", op, direct, target);
	}
	return 0;
}
