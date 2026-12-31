// SPDX-License-Identifier: GPL-2.0-only
struct model340 {
	unsigned int calls, mode;
	u32 words[3][4];
};

static unsigned long read340(void *ctx, u32 offset)
{
	static const u32 low[] = { 0x48, 0x6c, 0x74 };
	struct model340 *m = ctx;
	unsigned int n = m->calls++ % 12, region = n / 4, field = n % 4;

	if (!offset_allowed(offset) || offset != low[region] + 256 * (field + 1))
		return U32_MAX;
	switch (m->mode) {
	case 2: return 0;
	case 3: return 2;
	case 4: return offset;
	case 5: return ~0UL;
	case 6: return MTK_SIP_KERNEL_EMIMPU_READ;
	case 7: if (m->calls == 24) return 0;
		break;
	}
	return m->words[region][field];
}

#ifdef REPORT378
#include "model378.h"
#elif defined(REPLAY376)
#include "replay376.h"
#endif

static int inspect340(const struct miel_wmt_regions *w)
{
	static const struct {
		const char *reason;
		unsigned int calls;
	} cases[] = {
		{ "owner-lock-unverified", 24 }, { "owner-lock-unverified", 24 },
		{ "profile-mismatch", 24 }, { "command_echo", 4 },
		{ "offset_echo", 4 }, { "unsupported_or_error", 1 },
		{ "service_echo", 1 }, { "changed", 24 },
		{ "gps-conflict", 24 }, { "profile-mismatch", 24 },
		{ "context-changed", 24 }, { "apc_format", 3 },
	};
	u32 wifi = (w->wifi - SZ_1G) >> 16, conn = (w->conn - SZ_1G) >> 16;
	unsigned int i;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    offset_allowed(0x17c) || offset_allowed(0x548) || offset_allowed(0x149))
		return -EINVAL;
	for (i = 0; i < ARRAY_SIZE(cases); i++) {
		struct model340 m = { .mode = i, .words = {
			{ wifi, wifi + 95, 0xb6da28, 0xb6db6d },
			{ conn, conn + 79, 0xb6da28, 0xb6db6d },
			{ conn + 64, conn + 79, 0xb6da28, 0xb6db6d },
		} };
		struct emi_result r;

		if (i == 1)
			m.words[0][2] |= BIT(31);
		if (i == 8)
			m.words[2][2] ^= 1;
		if (i == 9)
			m.words[0][1]--;
		if (i == 11)
			m.words[0][2] |= BIT(30);
		r = observe(w, read340, &m);
#ifdef OBSERVE351
		/* Публикуем только контрольный снимок, остальные случаи проверяют ошибки. */
#ifdef REPORT378
		if (!i && replay378(w))
			return -EINVAL;
#elif defined(REPLAY376)
		if (!i && replay376(w, &m))
			return -EINVAL;
#else
		if (!i)
			report340(&r, true);
#endif
#endif
		if (r.calls != cases[i].calls || r.calls != m.calls ||
		    strcmp(reason340(&r, i != 10), cases[i].reason))
			return -EINVAL;
	}
	pr_info("MIEL19 V340 cases=12 regions=18,27,29 passes=2 writes=0 power=denied\n");
	return -EACCES;
}
