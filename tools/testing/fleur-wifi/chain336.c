// SPDX-License-Identifier: GPL-2.0-only
#define main event335_main
#include "event335.c"
#undef main
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>

typedef uint32_t u32;
struct reset_controller_dev { bool of_node; };
struct mtk_wdt_dev {
	struct reset_controller_dev rcdev;
	bool has_swsysrst_en;
	uintptr_t wdt_base;
};
#define container_of(p, type, member) ((type *)((char *)(p) - offsetof(type, member)))
#define spin_lock_irqsave(lock, flags) ((flags) = 1)
#define spin_unlock_irqrestore(lock, flags) assert(flags)
#define of_device_is_compatible(node, name) (node)
#define of_property_read_bool(node, name) (node)
#define BIT(n) (1U << (n))
#define U32_MAX UINT32_MAX

enum fault336 { BOOT, SURVIVE, FAST, RETAIN, NO_STATUS, DROP_SET, DROP_CLR,
	NO_IDLE, NO_LPBK, DELAYED, REUSED };
struct trace336 {
	u32 set, clear, reads, idle, calls;
	uint64_t reply;
};
static struct trace336 trace;
static enum fault336 scenario;
static u32 sw;
static bool restarted;

static u32 readl(uintptr_t addr)
{
	assert(addr == 0x18);
	return sw;
}

static void writel(u32 word, uintptr_t addr)
{
	assert(addr == 0x18 && (word & 0xff000000) == 0x88000000);
	bool set = word & BIT(12);

	if (scenario == (set ? DROP_SET : DROP_CLR))
		return;
	/* Латч запроса и эффект на ядре разделены как две гипотезы. */
	if (!set && (sw & BIT(12)) && scenario != SURVIVE && scenario != RETAIN)
		restarted = true;
	sw = word & 0xffffff;
	assert((sw & ~BIT(12)) == BIT(3));
}

#include "reset336.inc"

static struct { unsigned int mcu_base; } conn_reg = { 0x18002000 };
static u32 sample336(void)
{
	trace.reads++;
	if (scenario == NO_IDLE)
		return 0;
	/* Старый MCU может повторно выставить idle. Гарантия единственного
	 * издателя и очистки при сбросе в проверенных исходниках отсутствует. */
	if (trace.reads == 1 && scenario != FAST && scenario != RETAIN)
		return 0;
	return 0x1d1e;
}

#define CONSYS_REG_READ(addr) sample336()
#define usleep_range(lo, hi) ((void)0)
#define pr_err(...) ((void)0)
#define pr_info(...) ((void)0)
#include "poll330.inc"

static int run336(enum fault336 fault)
{
	struct mtk_wdt_dev wdt = { .rcdev.of_node = fault != NO_STATUS };
	struct reset_controller_dev *r = &wdt.rcdev;
	unsigned int id = MT6785_TOPRGU_CONN_MCU_RST;
	uint64_t token = fault == REUSED ? 1 : 2;
	const uint64_t expected = token, previous = 1;
	loop_op op = { { sizeof(token), (uintptr_t)&token } };
	int rc;

	scenario = fault;
	trace = (struct trace336){};
	sw = BIT(3);
	restarted = false;
	rc = toprgu_conn_status(r, id);
	if (rc)
		return rc;
	assert(!toprgu_reset_assert(r, id));
	if (toprgu_conn_status(r, id) != 1)
		return -EIO;
	trace.set = sw;
	assert(!toprgu_reset_deassert(r, id));
	if (toprgu_conn_status(r, id))
		return -EIO;
	trace.clear = sw;
	if (consys_polling_goto_idle_mt6781_gen(&trace.idle))
		return -ETIMEDOUT;

	/* Инициализация STP/WMT моделируется отдельно от ожидания ROM. */
	looping = 1;
	replay = fault == DELAYED || fault == REUSED;
	memcpy(echo, (uint8_t[]){ 2, 2, 9, 0, 0 }, 5);
	memcpy(echo + 5, &previous, sizeof(previous));
	gMtkWmtCtx.eDrvStatus[0] = fault == NO_LPBK ? 0 : DRV_STS_FUNC_ON;
	trace.calls++;
	if (opfunc_lpbk(&op))
		return -ENOTCONN;
	trace.reply = token;
	return token == expected ? 0 : -ESTALE;
}

static void compare336(enum fault336 start, enum fault336 old)
{
	assert(!run336(start) && restarted);
	struct trace336 a = trace;

	assert(!run336(old) && !restarted);
	assert(a.set == trace.set && a.clear == trace.clear && a.reads == trace.reads);
	assert(a.idle == trace.idle && a.calls == trace.calls && a.reply == trace.reply);
}

int main(void)
{
	compare336(BOOT, SURVIVE);
	compare336(FAST, RETAIN);
	assert(run336(NO_STATUS) == -EOPNOTSUPP && !trace.reads && sw == BIT(3));
	assert(run336(DROP_SET) == -EIO && !trace.reads);
	assert(run336(DROP_CLR) == -EIO && !trace.reads);
	assert(run336(NO_IDLE) == -ETIMEDOUT && trace.reads == 42 && !trace.calls);
	assert(run336(NO_LPBK) == -ENOTCONN);
	assert(run336(DELAYED) == -ESTALE);
	assert(!run336(REUSED) && trace.reply == 1);
	puts("V19_VM_CHAIN336 cases=11 identical_pairs=2 delayed=denied reuse=accepted proof=absent");
	return 0;
}
