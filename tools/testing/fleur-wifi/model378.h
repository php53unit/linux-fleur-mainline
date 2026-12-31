// SPDX-License-Identifier: GPL-2.0-only
struct model378 {
	unsigned int mode, calls;
};

static unsigned long ap378(void *ctx, u32 offset)
{
	struct model378 *m = ctx;
	unsigned int n = m->calls++, f = n % 4;

	if (offset != 0x17c + f * 0x100 || offset_allowed(offset))
		return ~0UL;
	switch (m->mode) {
	case 1: return 0;
	case 2: if (f == APC1) return 1;
		break;
	case 3: if (n == 7) return 1;
		break;
	case 4: return offset;
	case 5: return 2;
	case 6: return ~0UL;
	case 7: return MTK_SIP_KERNEL_EMIMPU_READ;
	case 8: if (f == EA) return 0x40000;
		break;
	}
	return f == EA ? 0x3ffff : 0;
}

static int replay378(const struct miel_wmt_regions *w)
{
	static const char * const expected[] = {
		"match", "zero", "mismatch", "changed", "invalid",
		"invalid", "invalid", "invalid", "invalid",
	};
	unsigned int i;

	/* Повторяем нулевую картину v377 для каждого ответа AP. */
	for (i = 0; i < ARRAY_SIZE(expected); i++) {
		struct model378 ap = { .mode = i };
		struct control378 c = {};
		struct model340 m = {};
		struct emi_result r;

		sample378(&c, ap378, &ap);
		r = observe(w, read340, &m);
		sample378(&c, ap378, &ap);
		if (ap.calls != 8 || m.calls != 24 || !r.complete ||
		    strcmp(reason340(&r, true), "profile-mismatch") ||
		    strcmp(status378(&c), expected[i]))
			return -EINVAL;
		if (i == REPLAY376) {
			pr_info("V378 model=%u control=%s\n", i, status378(&c));
			report378(&c, &r, true);
		}
	}
	return 0;
}
