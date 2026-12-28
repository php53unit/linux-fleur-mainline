// SPDX-License-Identifier: GPL-2.0-only
/* Только virt. Состояние MCDI в RAM, CPU_SUSPEND и питание не вызываются. */
#include <linux/amba/serial.h>
#include <linux/module.h>
#include <linux/of_address.h>
#include <linux/smp.h>
#include <linux/miel-lpm.h>
#include "miel-uart-tx.h"

static void miel_test_reply(struct miel_lpm_port *p);
#define MIEL_LPM_TEST_PEER
#include "miel-lpm-sspm.h"

#define CHECK(x) do { if (!(x)) return -EINVAL; } while (0)

static void __iomem *uart;
static u32 ram[MIEL_SBUF_END / 4], tx[32], rx[32], set, clr;
static u32 wake, offset;
static bool held, blocked, denied, revoke, silent, stale, lose_owner;
static unsigned int messages, releases;

static bool valid(void)
{
	return held && !revoke;
}

static u32 wake_bits(void)
{
	return wake;
}

static int take(unsigned int ch, struct miel_lpm_port *p)
{
	if (denied || held || ch != 11)
		return -EACCES;
	held = true;
	p->base = (void __iomem *)ram;
	p->tx = (u32 __iomem *)tx;
	p->rx = (u32 __iomem *)rx;
	p->set = (u32 __iomem *)&set;
	p->clr = (u32 __iomem *)&clr;
	p->valid = valid;
	p->wake = wake_bits;
	return 0;
}

static void release(bool uncertain)
{
	releases++;
	held = false;
	blocked = uncertain;
}

static const struct miel_lpm_owner provider = {
	.acquire = take,
	.release = release,
};

static void miel_test_reply(struct miel_lpm_port *p)
{
	messages++;
	if (set != BIT(10) || tx[10] != 0x4d000002 ||
	    memchr_inv(tx + 11, 0, 7 * sizeof(u32)) || silent)
		return;
	if (lose_owner)
		revoke = true;
	if (!stale)
		set = 0;
	rx[30] = offset;
	clr |= BIT(30);
}

static int request(int err, bool uncertain)
{
	struct miel_lpm_port p;
	bool acquired = false, poisoned = false;
	unsigned int before = releases;
	int ret;

	ret = miel_mcdi_acquire(&provider, &p, &acquired);
	CHECK(ret == err);
	CHECK(acquired == !denied);
	if (!ret) {
		CHECK(miel_ready(&p));
		wake ^= MIEL_WAKE_POWER;
		CHECK(!miel_ready(&p));
		wake ^= MIEL_WAKE_POWER;
	}
	if (uncertain)
		CHECK(miel_mcdi_get(&p) == -EACCES);
	miel_mcdi_release(&provider, &p, &acquired, &poisoned);
	miel_mcdi_release(&provider, &p, &acquired, &poisoned);
	CHECK(!held && !acquired && releases == before + !denied);
	CHECK(poisoned == uncertain && blocked == uncertain);
	return 0;
}

static int mailbox_tests(void)
{
	u32 *mb = ram + 0x20000 / 4;
	int i;

	CHECK(miel_sbuf_valid(0x27fcc) && !miel_sbuf_valid(0x27fd0));
	CHECK(!miel_sbuf_valid(0x1fffc) && !miel_sbuf_valid(0x20001));
	CHECK(!miel_sbuf_valid(0xfffffffc));
	CHECK(!miel_mcdi_ready(1, 7, 2, 2, 2, 3));
	CHECK(miel_mcdi_ready(0x6360, 15, 2, 2, 3, 3));
	CHECK(!miel_mcdi_ready(1, 7, 2, 1, 2, 2));
	CHECK(!miel_mcdi_ready(1, 7, 1, 2, 2, 2));
	CHECK(!miel_mcdi_ready(0, 7, 2, 2, 2, 2));
	denied = true;
	CHECK(!request(-EACCES, false));
	denied = false;
	for (i = 0; i < 4; i++) {
		wake = MIEL_WAKE_REQUIRED & ~BIT(i);
		CHECK(!request(-EACCES, false));
	}
	wake = MIEL_WAKE_REQUIRED;
	revoke = true;
	CHECK(!request(-EACCES, false));
	revoke = false;
	clr = BIT(30);
	CHECK(!request(-EBUSY, false) && clr == BIT(30) && !messages);
	/* Соседний ACK PMIC должен остаться на месте. */
	clr = BIT(21);
	offset = 0x20000;
	mb[0] = 1;
	mb[4] = 7;
	mb[6] = 2;
	mb[7] = 2;
	mb[8] = 1;
	CHECK(!request(-EAGAIN, false));
	mb[8] = 2;
	CHECK(!request(0, false) && clr == BIT(21) && messages == 2);
	CHECK(mb[0] == 1 && mb[4] == 7 && mb[6] == 2 && mb[7] == 2);
	offset = 0x28000;
	CHECK(!request(-ERANGE, true));
	stale = true;
	CHECK(!request(-EPROTO, true));
	stale = false;
	clr = set = 0;
	lose_owner = true;
	CHECK(!request(-ESTALE, true) && (clr & BIT(30)));
	lose_owner = revoke = false;
	clr = set = 0;
	silent = true;
	CHECK(!request(-ETIMEDOUT, true) && messages == 6);
	return 0;
}

/* Моделируем LCR/LSR/THR 8250 поверх выделенного PL011 виртуальной платы. */
static bool invalid, stall, discard, fail_last, reject, lose_wake;
static int out_count, clusters, restored;

static u32 read_uart(struct uart_port *port, unsigned int reg)
{
	u32 fr;

	if (reg == UART_LCR)
		return UART_LCR_WLEN8;
	if (reg != UART_LSR || invalid)
		return 0xff;
	if (stall)
		return 0;
	fr = readl(uart + UART01x_FR);
	return ((fr & UART01x_FR_TXFF) ? 0 : UART_LSR_THRE) |
	       ((fr & UART01x_FR_BUSY) ? 0 : UART_LSR_TEMT);
}

static void write_uart(struct uart_port *port, unsigned int reg, u32 val)
{
	if (reg == UART_TX) {
		out_count++;
		if (!discard)
			writel(val, uart + UART01x_DR);
	}
}

static struct uart_port model = {
	.serial_in = read_uart,
	.serial_out = write_uart,
};

static int mark(enum miel_lpm_step step, int rc)
{
	struct miel_lpm_frame f;

	if (fail_last && step == LPM_LAST)
		return -EIO;
	miel_lpm_frame_init(&f, 0x18ab, step, raw_smp_processor_id(), rc);
	return miel_uart_frame(&model, (const u8 *)&f, sizeof(f));
}

static bool ready(void)
{
	return !lose_wake;
}

static int cluster_down(void)
{
	if (reject)
		return -EBUSY;
	clusters++;
	return 0;
}

static int cluster_up(void)
{
	restored++;
	return 0;
}

static const struct miel_lpm_actions actions = {
	.ready = ready,
	.cluster_enter = cluster_down,
	.cluster_exit = cluster_up,
	.mark = mark,
};

static struct miel_round r;
static int result;

static void join(void *arg)
{
	result = miel_before_suspend(&r, &actions, raw_smp_processor_id());
}

static void leave(void *arg)
{
	result = miel_after_suspend(&r, &actions, raw_smp_processor_id(), 0);
}

static DEFINE_RAW_SPINLOCK(test_lock);
static int parallel_error;

static void parallel(void *leaving)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&test_lock, flags);
	if (leaving)
		leave(NULL);
	else
		join(NULL);
	if (result)
		parallel_error = result;
	raw_spin_unlock_irqrestore(&test_lock, flags);
}

static int cycles(void)
{
	int i;

	discard = true;
	invalid = true;
	CHECK(mark(LPM_READY, 0) == -EIO);
	invalid = false;
	stall = true;
	CHECK(mark(LPM_READY, 0) == -ETIMEDOUT && !out_count);
	stall = false;
	CHECK(miel_join(&r, 8) == -EINVAL && miel_leave(&r, 0) == -EINVAL);
	for (i = 0; i < 7; i++)
		CHECK(!miel_before_suspend(&r, &actions, i));
	CHECK(!clusters && miel_join(&r, 6) == -EINVAL);
	lose_wake = true;
	CHECK(miel_before_suspend(&r, &actions, 7) == -EBUSY);
	lose_wake = false;
	reject = true;
	CHECK(miel_before_suspend(&r, &actions, 7) == -EBUSY);
	reject = false;
	CHECK(!clusters && !restored && !r.full && !r.reached && r.inside == 0x7f);
	fail_last = true;
	CHECK(miel_before_suspend(&r, &actions, 7) == -EIO);
	fail_last = false;
	CHECK(clusters == 1 && restored == 1 && !r.full && r.inside == 0x7f);
	CHECK(!miel_before_suspend(&r, &actions, 7));
	CHECK(miel_after_suspend(&r, &actions, 2, -EOPNOTSUPP) == -EOPNOTSUPP);
	r.error = -EOPNOTSUPP;
	CHECK(miel_join(&r, 2) == -EOPNOTSUPP);
	for (i = 7; i >= 0; i--)
		if (i != 2)
			CHECK(!miel_after_suspend(&r, &actions, i, 0));
	CHECK(!r.inside && clusters == 2 && restored == 2);

	/* Реальные CPU virt, детерминированный порядок, без сна и SMC. */
	r = (struct miel_round){};
	out_count = 0;
	discard = false;
	CHECK(!mark(LPM_READY, 0));
	for (i = 0; i < MIEL_CPUS; i++)
		CHECK(!smp_call_function_single(i, join, NULL, 1) && !result);
	CHECK(r.full && r.inside == 0xff && clusters == 3);
	for (i = 0; i < MIEL_CPUS; i++)
		CHECK(!smp_call_function_single((i + 3) % MIEL_CPUS, leave, NULL, 1) && !result);
	CHECK(!r.full && !r.inside && restored == 3);
	CHECK(!mark(LPM_DONE, 0) && out_count == 18 * 16);

	discard = true;
	for (i = 0; i < 32; i++) {
		r = (struct miel_round){};
		on_each_cpu(parallel, NULL, 1);
		CHECK(!parallel_error && r.full && r.reached && r.inside == 0xff);
		on_each_cpu(parallel, &r, 1);
		CHECK(!parallel_error && !r.inside && !r.full);
	}
	CHECK(clusters == 35 && restored == clusters);
	return 0;
}

static int __init lpm_test(void)
{
	struct device_node *np __free(device_node) =
		of_find_node_by_path("/pl011@9000000");
	struct resource res;
	int ret;

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("xiaomi,miel") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    !of_property_read_bool(of_root, "fleur,pm25-uart-test") ||
	    !np || !of_device_is_compatible(np, "arm,pl011") ||
	    of_device_is_available(np) || of_address_to_resource(np, 0, &res) ||
	    res.start != 0x09000000 || resource_size(&res) != SZ_4K ||
	    num_online_cpus() != MIEL_CPUS)
		return -ENODEV;
	if (!request_mem_region(res.start, SZ_4K, "miel-lpm-test"))
		return -EBUSY;
	ret = -ENOMEM;
	uart = ioremap(res.start, SZ_4K);
	if (uart) {
		writel(UART01x_CR_UARTEN | UART011_CR_TXE, uart + UART011_CR);
		ret = mailbox_tests();
		if (!ret)
			ret = cycles();
		iounmap(uart);
	}
	release_mem_region(res.start, SZ_4K);
	return ret;
}
module_init(lpm_test);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU-only MT6781 LPM and UART tests");
