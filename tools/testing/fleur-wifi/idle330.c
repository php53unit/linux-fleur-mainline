// SPDX-License-Identifier: GPL-2.0-only
/* В госте выполняется код опроса AP. Содержимое патча MCU остаётся данными. */
#define main layout327_main
#include "layout327.c"
#undef main

enum scenario { COLD, READY, STALE, TIMEOUT, WRITE, TRANSIENT };
static enum scenario mode;
static unsigned int reads, sleeps, writes;
static struct { unsigned int mcu_base; } conn_reg = { 1 };
static unsigned char before[0x30000], gps[0x100000];

static unsigned int sample(void)
{
	reads++;
	if (reads == 2 && (mode == WRITE || mode == TRANSIENT)) {
		ram[LOG + 48] ^= 1;
		writes++;
	}
	if (reads == 3 && mode == TRANSIENT) {
		ram[LOG + 48] ^= 1;
		writes++;
	}
	return mode == STALE || (mode != TIMEOUT && reads >= 3) ? 0x1d1e : 0;
}

#define CONSYS_REG_READ(addr) sample()
#define usleep_range(lo, hi) do { assert((lo) == 5000 && (hi) == 6000); sleeps++; } while (0)
#define pr_info(...) ((void)0)
#define pr_err(...) ((void)0)
#include "poll330.inc"

static void run(const char *suffix, size_t literal)
{
	for (mode = COLD; mode <= TRANSIENT; mode++) {
		unsigned int status = 0;
		int rc;

		memset(ram, 0xa5, sizeof(ram));
		memset(ram + LOG, 0, 64);
		if (mode == READY)
			memcpy(ram + LOG + 56, "EMIFWLOG", 8);
		memcpy(before, ram + LOG, sizeof(before));
		memcpy(gps, ram + GPS, sizeof(gps));
		load_profile329(suffix);
		assert(!memcmp(ram + literal, "EMIFWLOG", 8));
		assert(!memcmp(before, ram + LOG, sizeof(before)));
		assert((!memcmp(ram + LOG + 56, "EMIFWLOG", 8)) == (mode == READY));
		reads = sleeps = writes = 0;
		rc = consys_polling_goto_idle_mt6781_gen(&status);
		assert(rc == (mode == TIMEOUT ? -1 : 0));
		assert(status == (mode == TIMEOUT ? 0 : 0x1d1e));
		assert(reads == (mode == TIMEOUT ? 42 : mode == STALE ? 1 : 3));
		assert(sleeps == (mode == TIMEOUT ? 41 : mode == STALE ? 0 : 1));
		/* Снимки до и после не показывают запись с возвратом старого значения. */
		assert(writes == (mode == WRITE ? 1 : mode == TRANSIENT ? 2 : 0));
		assert(!!memcmp(before, ram + LOG, sizeof(before)) == (mode == WRITE));
		assert(!memcmp(gps, ram + GPS, sizeof(gps)));
	}
}

int main(void)
{
	run("2_1", 0x2d258);
	run("2a_1", 0x2d000);
	puts("V19_VM_IDLE330 profiles=2 cases=12 stale=accepted write=undetected timeout_reads=42");
	return 0;
}
