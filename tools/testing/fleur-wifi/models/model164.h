static int run164(void)
{
	/* Две пары из Image и синтетические варианты для проверки границ. */
	static const struct { u32 pc, adrp, add; } cases[] = {
		{0x6e0300, 0x90006da1, 0x91041021},
		{0x1711e64, 0xd0003420, 0x9132a000},
		{0x6e1004, 0xf0ffffe1, 0x91099022},
		{0x6e1004, 0xf0ffffe1, 0x91099002},
		{0x6e1004, 0xf0ffffe1, 0x91499022},
		{0x6e1004, 0x70ffffe1, 0x91099022},
	};
	u32 i;

	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		u32 op = cases[i].adrp, add = cases[i].add;
		u32 imm = ((op >> 5 & 0x7ffff) << 2) | (op >> 29 & 3);
		bool valid = (op & 0x9f000000) == 0x90000000 && (op & 31) != 31 &&
			(add & 0xffc003e0) == (0x91000000 | ((op & 31) << 5));
		/* ADRP всегда использует страницы 4 КиБ независимо от PAGE_SIZE. */
		s64 addr = (cases[i].pc & ~4095U) + (s64)sign_extend32(imm, 20) * 4096 +
			   ((add >> 10) & 4095);

		printk(KERN_INFO "V164_ADDR %u %u %llx\n", i, valid, valid ? (u64)addr : 0);
	}
	return 0;
}
