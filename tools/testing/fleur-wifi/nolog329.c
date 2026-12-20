// SPDX-License-Identifier: GPL-2.0-only
/* Только ARM64 userspace. Буфер и проверенные загрузчики фрагментов из v327. */
#define main layout327_main
#include "layout327.c"
#undef main

static unsigned int trace;
static void protect(void) { trace = trace * 10 + 1; }
static void remap(void) { trace = trace * 10 + 2; }

static void dump(void **addr, int enable)
{
	assert(enable && addr);
	trace = trace * 10 + 3;
	memset(ram + 0x88000, 0, 0xc8000);
}

static void logger(void *dev)
{
	assert(dev);
	trace = trace * 10 + 4;
	memset(ram + LOG, 0, 0x30000);
	memcpy(ram + LOG + 56, "EMIFWLOG", 8);
}

static const struct ops329 {
	void (*consys_ic_emi_mpu_set_region_protection)(void);
	void (*consys_ic_emi_set_remapping_reg)(void);
	void (*consys_ic_emi_coredump_remapping)(void **, int);
	void (*consys_ic_dedicated_log_path_init)(void *);
} callbacks = { protect, remap, dump, logger };

static const struct ops329 *wmt_consys_ic_ops = &callbacks;
static void *pEmibaseaddr, *pConnsysEmiStart, *pdev = ram;
static const size_t gConEmiSize = sizeof(ram);
#define memset_io memset
#define iounmap(p) ((void)(p))

static void stock_on(void)
{
#define CONFIG_MTK_CONNSYS_DEDICATED_LOG_PATH
#include "probe329.inc"
#undef CONFIG_MTK_CONNSYS_DEDICATED_LOG_PATH
}

static void stock_off(void)
{
#include "probe329.inc"
}

static int isolated(void)
{
	static const unsigned char empty[64];

	/* Не стираем чужую таблицу или оставшуюся от прежнего запуска метку. */
	if (memcmp(ram + LOG, empty, sizeof(empty)))
		return 0;
#include "narrow329.inc"
	return 1;
}

static unsigned char saved[sizeof(ram)];

static void setup(void)
{
	trace = count = 0;
	pConnsysEmiStart = ram;
	memset(ram, 0xa5, sizeof(ram));
	memset(ram + LOG, 0, 64);
}

int main(void)
{
	setup();
	stock_on();
	assert(trace == 1234 && !memcmp(ram + LOG + 56, "EMIFWLOG", 8));
	assert(!ram[GPS] && !ram[0x7c120]);
	setup();
	stock_off();
	assert(trace == 123 && !ram[GPS] && !ram[0x7c120]);

	for (unsigned int i = 0; i < 2; i++) {
		setup();
		memcpy(saved, ram, sizeof(ram));
		assert(isolated() && trace == 123);
		load_profile329(i ? "2a_1" : "2_1");
		assert(!memcmp(saved + LOG, ram + LOG, 0x30000));
		assert(!memcmp(saved + GPS, ram + GPS, sizeof(ram) - GPS));
	}
	setup();
	memcpy(ram + LOG + 56, "EMIFWLOG", 8);
	memcpy(saved, ram, sizeof(ram));
	assert(!isolated() && !trace && !memcmp(saved, ram, sizeof(ram)));
	puts("V19_VM_NOLOG329 stock_clear=2 isolated=2 stale=blocked gps=preserved");
	return 0;
}
