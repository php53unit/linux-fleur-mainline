// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/of.h>
#include "lease342.h"
#include "read.h"

enum scenario350 { IDLE, ACTIVE, UNKNOWN, CHANGE, RESTORE, ERROR350 };

struct model350 {
	enum scenario350 mode;
	u32 words[COUNT][WORDS];
	unsigned int calls, activity;
};

static unsigned long read350(void *arg, u32 offset)
{
	struct model350 *m = arg;
	unsigned int n = m->calls++ % 12;

	if (!offset_allowed(offset) ||
	    offset != (n % 4 + 1) * 256 + regions[n / 4] * 4)
		return U32_MAX;
	if (m->mode == ACTIVE)
		m->activity++;
	if (m->mode == ERROR350)
		return U32_MAX;
	/* Смена APC уже прочитанного региона и возможный возврат до второго прохода. */
	if (m->calls == 12 && (m->mode == CHANGE || m->mode == RESTORE))
		m->words[WIFI][APC0] ^= 1;
	if (m->calls == 13 && m->mode == RESTORE)
		m->words[WIFI][APC0] ^= 1;
	return m->words[n / 4][n % 4];
}

static int compare350(const struct miel_wmt_regions *p, void *unused)
{
	struct miel_wmt_regions after;
	u32 wifi = (p->wifi - DRAM_BASE) >> 16, conn = (p->conn - DRAM_BASE) >> 16;
	unsigned int i;

	if (!pools_valid(p))
		return -EINVAL;
	for (i = IDLE; i <= ERROR350; i++) {
		struct model350 m = { .mode = i, .words = {
			{ wifi, wifi + 95, 0xb6da28, 0xb6db6d },
			{ conn, conn + 79, 0xb6da28, 0xb6db6d },
			{ conn + 64, conn + 79, 0xb6da28, 0xb6db6d },
		} };
		struct emi_result r = observe(p, read350, &m);

		if (r.calls != m.calls || (i == ACTIVE && m.activity != 24))
			return -EINVAL;
		if (i == CHANGE || i == ERROR350) {
			if (r.complete || r.calls != (i == CHANGE ? 15 : 1) ||
			    strcmp(r.reason, i == CHANGE ? "changed" : "unsupported_or_error"))
				return -EINVAL;
		} else if (!r.complete || !r.match || r.calls != 24) {
			return -EINVAL;
		}
		pr_info("V350 case=%u calls=%u result=%s\n", i, r.calls, r.reason);
	}
	if (miel_wmt_memory_get(&after) || memcmp(&after, p, sizeof(after)))
		return -ESTALE;
	return 0;
}

static int __init start350(void)
{
	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	return miel_wmt_memory_session(compare350, NULL);
}
static void __exit end350(void) {}
module_init(start350);
module_exit(end350);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU-only EMI observation consistency tests");
