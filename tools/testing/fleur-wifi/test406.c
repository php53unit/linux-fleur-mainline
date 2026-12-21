// SPDX-License-Identifier: GPL-2.0-only
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/of.h>
#include "probe406.h"
#include "lease406.h"
#include "handoff406.h"
#include "gen4m-live406.h"
#include "dma406.h"
#include "axi-drain406.h"
#include "live-owner406.h"
#include "axi-snapshot406.h"
#include "rom-live406.h"

struct trial406 {
	struct leased_probe406 leased;
	int scenario;
	unsigned int commits, rollbacks;
	bool finished;
};

static int forbidden(const struct miel_wmt_regions *pools, void *ctx)
{
	return -EINVAL;
}

static int probe(struct probe406 *p)
{
	struct trial406 *t = container_of(p, struct trial406, leased.op);

	struct miel_wmt_regions rival;

	if (t->leased.pools.conn_size != 5 * 1024 * 1024 ||
	    miel_wmt_memory_get(&rival) != -EBUSY ||
	    miel_wmt_memory_session(forbidden, NULL) != -EBUSY)
		return -EINVAL;
	if (t->scenario == 2)
		msleep(200);
	t->finished = true;
	return t->scenario == 1 || t->scenario == 4 ? -EIO : 0;
}

static int commit(struct probe406 *p)
{
	struct trial406 *t = container_of(p, struct trial406, leased.op);

	t->commits++;
	return !t->finished || t->scenario == 3 ? -EIO : 0;
}

static int rollback(struct probe406 *p)
{
	struct trial406 *t = container_of(p, struct trial406, leased.op);

	t->rollbacks++;
	if (miel_wmt_memory_session(forbidden, NULL) != -EBUSY)
		return -EINVAL;
	return t->scenario == 4 ? -EIO : 0;
}

struct temporary406 {
	int step, fail;
};

static int ready406(void *ctx)
{
	struct temporary406 *t = ctx;

	return ++t->step == 1 && t->fail != 1 ? 0 : -EACCES;
}

static int start406(void *ctx)
{
	struct temporary406 *t = ctx;

	return ++t->step == 2 && t->fail != 2 ? 0 : -EIO;
}

static int stop406(void *ctx)
{
	struct temporary406 *t = ctx;

	return ++t->step == 3 && t->fail != 3 ? 0 : -EIO;
}

static int check_handoff406(const struct miel_wmt_regions *pools, void *arg)
{
	static const int expected[] = { 0, -EACCES, -EIO, -EUCLEAN };
	int fail;

	if (!pools->conn_size || miel_wmt_memory_session(forbidden, NULL) != -EBUSY)
		return -EINVAL;
	for (fail = 0; fail < ARRAY_SIZE(expected); fail++) {
		struct temporary406 state = { .fail = fail };
		struct handoff406 h = {
			.ctx = &state, .check = ready406, .start = start406, .stop = stop406,
		};

		if (handoff406_run(&h) != expected[fail] ||
		    state.step != (fail == 1 ? 1 : 3))
			return -EINVAL;
	}
	pr_info("V406_HANDOFF passed=4\n");
	return 0;
}

static int sample_live406(void *ctx, struct live_evidence406 *out)
{
	*out = *(struct live_evidence406 *)ctx;
	return 0;
}

static int unexpected_live406(void *ctx)
{
	return -EINVAL;
}

static int check_gen4m406(const struct miel_wmt_regions *pools, void *ctx)
{
	int (*live)(const struct miel_gen4m_live406 *);
	struct live_evidence406 evidence = { .epoch = 1, .exclusive = true };
	struct live_owner406 proof = {
		.ctx = &evidence, .epoch = 1, .sample = sample_live406,
		.use = unexpected_live406, .quiesce = unexpected_live406,
	};
	struct miel_gen4m_live406 owner;
	int ret;

	if (live_owner406_ops(&proof, &owner))
		return -EINVAL;
	live = symbol_get(miel_gen4m_live406);
	if (!live)
		return -ENOENT;
	{
		const struct rom_live406 entry = { .owner = &owner, .enter = live };

		ret = rom_live406_run(&entry, 0x1d1e, 0xf, 0);
	}
	symbol_put(miel_gen4m_live406);
	if (ret != -EACCES)
		return -EINVAL;
	/* Проверка выхода в том же сеансе. Значения подаёт модель. */
	evidence.powered = evidence.emi27_verified = evidence.emi18_verified = true;
	if (owner.check(owner.ctx) != -EACCES)
		return -EINVAL;
	evidence.emi18_locked = true;
	evidence.dma[0] = evidence.dma[1] = (struct dma406_sample) {
		.valid = true, .irq_quiet = true, .axi_idle = true,
	};
	evidence.drain = (struct axi_drain406) {
		.valid = true, .request = 0x56000, .ack = 0x56000, .fresh_barrier = true,
	};
	if (owner.check(owner.ctx) || owner.stopped(owner.ctx) != -ENODATA)
		return -EINVAL;
	evidence.drain.responses_drained = true;
	if (owner.stopped(owner.ctx))
		return -EINVAL;
	evidence.epoch++;
	if (owner.stopped(owner.ctx) != -ESTALE)
		return -EINVAL;
	pr_info("V406_OWNER lock=required drain=required epoch=checked\n");
	pr_info("V406_GEN4M_LIVE rejected_without_power_proof=1\n");
	return 0;
}

static bool live_guard;
module_param(live_guard, bool, 0400);

static int check_dma406(void)
{
	const struct dma406_sample idle = { .valid = true, .irq_quiet = true, .axi_idle = true };
	struct dma406_sample a = idle, b = idle;
	unsigned int bit;

	if (dma406_stopped(&a, &b))
		return -EINVAL;
	for (bit = 0; bit < 4; bit++) {
		a.glo_cfg = BIT(bit);
		if (dma406_stopped(&a, &b) != -EAGAIN ||
		    dma406_stopped(&a, &a) != -EBUSY)
			return -EINVAL;
	}
	a = idle;
	a.axi_idle = false;
	if (dma406_stopped(&a, &b) != -EBUSY)
		return -EINVAL;
	a = idle;
	a.irq_quiet = false;
	if (dma406_stopped(&a, &b) != -EBUSY)
		return -EINVAL;
	a = idle;
	a.glo_cfg = U32_MAX;
	if (dma406_stopped(&a, &b) != -ENODATA)
		return -EINVAL;
	a = idle;
	a.valid = false;
	if (dma406_stopped(&a, &b) != -ENODATA)
		return -EINVAL;
	pr_info("V406_DMA stopped=verified busy=blocked drain=required\n");
	return 0;
}

static int check_axi_drain406(void)
{
	struct axi_drain406 s = { .valid = true, .request = 0x56000, .ack = 0x56000 };

	if (axi_drain406_check(&s) != -ENODATA)
		return -EINVAL;
	s.fresh_barrier = true;
	if (axi_drain406_check(&s) != -ENODATA)
		return -EINVAL;
	s.responses_drained = true;
	if (axi_drain406_check(&s))
		return -EINVAL;
	s.ack = 0x50000;
	if (axi_drain406_check(&s) != -EAGAIN)
		return -EINVAL;
	s.ack = U32_MAX;
	if (axi_drain406_check(&s) != -ENODATA)
		return -EINVAL;
	pr_info("V406_AXI_DRAIN ack_only=blocked fresh_and_drained=accepted\n");
	return 0;
}

static int mock_axi_word406(void *ctx, u32 off, u32 *result)
{
	bool after = *(bool *)ctx;

	switch (off) {
	case 0xbc018: *result = after ? 0 : 0x1234; return 0;
	case 0xbc020: *result = after ? 0 : 0x80; return 0;
	default: return -EINVAL;
	}
}

static int check_axi_snapshot406(void)
{
	struct axi_capture406 capture = {};
	char buf[43];
	bool after = false;

	axi_snapshot406_read(&capture.before, mock_axi_word406, &after);
	after = true;
	axi_snapshot406_read(&capture.after, mock_axi_word406, &after);
	axi_snapshot406_format(buf, sizeof(buf), &capture);
	if (strcmp(buf, "axidbg=00001234:00000080/00000000:00000000"))
		return -EINVAL;
	pr_info("V406_AXI_DEBUG %s\n", buf);
	axi_snapshot406_read(&capture.after, NULL, NULL);
	axi_snapshot406_format(buf, sizeof(buf), &capture);
	return strcmp(buf, "axidbg=00001234:00000080/unknown") ? -EINVAL : 0;
}

static int __init test406_init(void)
{
	const int expected[] = { 0, -EIO, -ETIMEDOUT, -EIO, -EUCLEAN };
	unsigned int i;

	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	if (rom_live406_run(NULL, 0, 0xf, 0) != -ESTALE ||
	    rom_live406_run(NULL, 0x1d1e, 0x7, 0) != -ESTALE ||
	    rom_live406_run(NULL, 0x1d1e, 0xf, 1) != -ESTALE ||
	    rom_live406_run(NULL, 0x1d1e, 0xf, 0) != -ENODATA)
		return -EINVAL;
	pr_info("V406_ROM_GATE stale=blocked provider=required\n");
	if (check_axi_snapshot406() || check_axi_drain406() || check_dma406())
		return -EINVAL;
	if (live_guard && miel_wmt_memory_session(check_gen4m406, NULL))
		return -EINVAL;
	if (miel_wmt_memory_session(check_handoff406, NULL))
		return -EINVAL;
	for (i = 0; i < ARRAY_SIZE(expected); i++) {
		struct trial406 t = {
			.leased = { .op = { .probe = probe, .commit = commit, .rollback = rollback },
				    .timeout = i == 2 ? 1 : HZ },
			.scenario = i,
		};

		if (leased_probe406_run(&t.leased) != expected[i] ||
		    t.commits != (i == 0 || i == 3) || t.rollbacks != !!i ||
		    t.leased.op.blocked != (i == 4) ||
		    (i == 4 && leased_probe406_run(&t.leased) != -EUCLEAN))
			return -EINVAL;
	}
	{
		struct miel_wmt_regions snapshot;
		struct leased_probe406 fresh = {};

		if (miel_wmt_memory_get(&snapshot) != -EUCLEAN ||
		    snapshot.conn_size || snapshot.wifi_size ||
		    leased_probe406_run(&fresh) != -EUCLEAN ||
		    miel_wmt_memory_block406() != -EPERM)
			return -EINVAL;
	}
	pr_info("V406_PROBE passed=5 provider_blocked=1\n");
	return 0;
}

module_init(test406_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur asynchronous probe lifecycle test");
