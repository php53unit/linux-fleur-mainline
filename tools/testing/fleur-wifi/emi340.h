// SPDX-License-Identifier: GPL-2.0-only
#include "read.h"

/* Не публикуем частичный снимок. Даже точные APC не раскрывают флаг
 * блокировки ATF и не передают владельцу права на включение питания. */
static const char *reason340(const struct emi_result *r, bool stable)
{
	unsigned int pages = 0;

	if (!stable)
		return "context-changed";
	if (!r->complete)
		return r->reason;
	if (!strcmp(shared(r, &pages), "conflict"))
		return "gps-conflict";
	if (!r->match || pages != 16)
		return "profile-mismatch";
	return "owner-lock-unverified";
}

#if !defined(VIRT340) || defined(OBSERVE351)
static void report340(const struct emi_result *r, bool stable)
{
	unsigned int i;

	if (stable && r->complete)
		for (i = 0; i < COUNT; i++)
#ifdef REPORT377
			/* Оба слова берём из уже проверенного снимка без новых SMC. */
			pr_info("FLEUR340 region=%u range=%s apc=%s apc0=%08x apc1=%08x\n",
				regions[i], r->range[i], r->policy[i],
				r->words[i][APC0], r->words[i][APC1]);
#else
			pr_info("FLEUR340 region=%u range=%s apc=%s\n",
				regions[i], r->range[i], r->policy[i]);
#endif
	pr_info("FLEUR340 calls=%u stop=%s lock=unknown owner=unknown writes=0 power=untouched\n",
		r->calls, reason340(r, stable));
}
#endif

#ifdef REPORT378
#include <linux/arm-smccc.h>
#include "control378.h"
#endif

#ifdef VIRT340
#include "virt340.h"
#else
#include <linux/arm-smccc.h>
#include "board.h"
#include "slot-b.h"
#include "board340.inc"

static bool confirm_read;
module_param(confirm_read, bool, 0000);

static int inspect340(const struct miel_wmt_regions *dt)
{
	struct miel_wmt_regions before, after;
	struct emi_result r;
#ifdef REPORT378
	struct control378 control = {};
#endif
	bool stable;

	if (!confirm_read) {
		pr_info("FLEUR340 stop=read-not-requested calls=0 power=untouched\n");
		return -EPERM;
	}
	if (!board_ok() || miel_wmt_memory_get(&before) || !pools_valid(&before) ||
	    memcmp(dt, &before, sizeof(before))) {
		pr_info("FLEUR340 stop=board-or-pools calls=0 power=untouched\n");
		return -ENODEV;
	}
#ifdef REPORT378
	/* Обрамляем существующие два прохода независимыми снимками AP. */
	sample378(&control, read378, NULL);
#endif
	r = observe(&before, emi_mpu_smc_read, NULL);
#ifdef REPORT378
	if (r.complete)
		sample378(&control, read378, NULL);
#endif
	stable = !miel_wmt_memory_get(&after) && !memcmp(&before, &after, sizeof(after)) &&
		 board_ok();
#ifdef REPORT378
	report378(&control, &r, stable);
#else
	report340(&r, stable);
#endif
	return -EACCES;
}
#endif

#ifdef EMI342
#include "owner342.h"
#elif defined(EMI341)
#include "owner341.h"
#endif

static int pools340(struct device_node *c, struct device_node *w)
{
	const struct reserved_mem *conn = miel_find_pool(c, 0);
	const struct reserved_mem *wifi = miel_find_pool(w, 0);
	struct miel_wmt_regions dt;

	if (miel_emi_check(conn, wifi))
		return -ENODEV;

	dt = (struct miel_wmt_regions) {
		.conn = conn->base, .conn_size = conn->size,
		.wifi = wifi->base, .wifi_size = wifi->size,
	};
#ifdef EMI342
	return inspect342(&dt);
#elif defined(EMI341)
	return inspect341(&dt);
#else
	return inspect340(&dt);
#endif
}
