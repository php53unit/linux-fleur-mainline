static int run219(void)
{
	unsigned int i;

	for (i = 0; i < 16; i++) {
		u32 state = i & 3;
		bool no_ack = i & 4, removed = i & 8;
		/* Ответ OID задаётся константой в другом перечислении. */
		u32 oid = 4;
		bool request = state == 0 && !no_ack && !removed;

		printk(KERN_INFO "V219_POWER %u %u %u %u %u\n",
		       i, oid, state, state == 3, request);
	}
	return 0;
}
