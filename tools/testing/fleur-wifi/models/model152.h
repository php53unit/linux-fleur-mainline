static int run152(void)
{
	u32 i, j;

	for (i = 0; i < 8192; i++) {
		/* Два возможных TOPAXI ID при потере старшего бита. */
		bool low = conn151(top151, ARRAY_SIZE(top151), i);
		bool high = conn151(top151, ARRAY_SIZE(top151), i | BIT(13));

		for (j = 0; j < 4; j++) {
			u32 word = (j << 21) | (i << 8) | 0x7f;

			if (AW152_ID(word) != i || AW152_VALID(word) != (j >> 1) ||
			    AW152_SECURE(word) != (j & 1))
				return -EINVAL;
		}
		if (low || high)
			printk(KERN_INFO "V152_ID %x %u %u\n", i, low, high);
	}

	for (i = 0; i < 256; i++) {
		/* Одна обычная запись AXI4. AW и последний W уже приняты.
		 * B и счётчик запросов доступны только внутри модели.
		 */
		bool valid = i & 1, ready = i & 2, same_id = i & 4;
		bool aw_visible = i & 8, another = i & 16, frozen = i & 32;
		u32 resp = i >> 6;
		bool accepted = valid && ready;
		bool matched = accepted && same_id;
		u32 pending = 1 + another - matched;
		bool allow = frozen && !pending && resp == 0;

		printk(KERN_INFO "V152_B %u %u %u %u %u %u\n",
		       i, aw_visible, accepted, matched, pending, allow);
	}
	return 0;
}
