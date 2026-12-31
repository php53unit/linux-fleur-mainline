// SPDX-License-Identifier: GPL-2.0-only
/* AP охватывает окно защиты, которое шире физической DRAM. Его EA
 * проверяется отдельно, без расширения offset_allowed и check_word. */
struct control378 {
	u32 first[WORDS];
	unsigned int calls;
	bool invalid, changed;
};

static const u32 offsets378[] = { 0x17c, 0x27c, 0x37c, 0x47c };

static void sample378(struct control378 *c, emi_reader readfn, void *ctx)
{
	bool echo = true, command = true, second = c->calls != 0;
	unsigned int i;

	for (i = 0; i < WORDS; i++) {
		unsigned long raw = readfn(ctx, offsets378[i]);
		u32 v = raw;

		c->calls++;
		if (i <= EA ? raw > 0x3ffff : check_word(raw, i) != NULL)
			c->invalid = true;
		echo &= v == offsets378[i];
		command &= v == 2;
		if (!second)
			c->first[i] = v;
		else if (c->first[i] != v)
			c->changed = true;
	}
	c->invalid |= echo || command;
}

static const char *status378(const struct control378 *c)
{
	const u32 *v = c->first;

	if (c->calls != 2 * WORDS || c->invalid)
		return "invalid";
	if (c->changed)
		return "changed";
	if (!v[SA] && !v[APC0] && !v[APC1]) {
		if (v[EA] == 0x3ffff)
			return "match";
		if (!v[EA])
			return "zero";
	}
	return "mismatch";
}

/* Результат контроля не меняет причину запрета питания. */
static void report378(const struct control378 *c, const struct emi_result *r, bool stable)
{
	if (stable && r->complete)
		pr_info("FLEUR340 control31=%s reads=%u\n", status378(c), c->calls);
	report340(r, stable);
}

#ifndef VIRT340
static unsigned long read378(void *ctx, u32 offset)
{
	struct arm_smccc_res res;

	switch (offset) {
	case 0x17c:
	case 0x27c:
	case 0x37c:
	case 0x47c:
		arm_smccc_smc(MTK_SIP_KERNEL_EMIMPU_READ, offset, 0, 0, 0, 0, 0, 0, &res);
		return res.a0;
	default:
		return -EINVAL;
	}
}
#endif
