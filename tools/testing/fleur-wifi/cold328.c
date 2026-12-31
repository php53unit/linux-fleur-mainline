// SPDX-License-Identifier: GPL-2.0-only
/* Исполняется в госте ARM64. Команды контроллеру заменены учётом вызовов. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int INT32;
static unsigned int trace, reset, fail, gBTCalResultSize, gWiFiCalSize, gWiFiCalAddrOffset;
static void *gBTCalResult, *gWiFiCalResult;

static int record(unsigned int step)
{
	trace = 10 * trace + step;
	return fail == step ? -1 : 0;
}

#define CFG_CALIBRATION_BACKUP_RESTORE 1
#define WMT_INFO_FUNC(...) ((void)0)
#define WMT_ERR_FUNC(...) ((void)0)
#define osal_free free
#define mtk_consys_is_calibration_backup_restore_support() 1
#define mtk_wcn_stp_assert_flow_get() reset
#define mtk_wcn_soc_calibration_restore() record(1)
#define wmt_core_init_script(...) record(2)
#define mtk_wcn_soc_calibration_backup() record(3)
#include "cal328.inc"

static void calibration(void)
{
	/* Обычный запуск не нуждается в адресе предыдущей калибровки. */
	assert(!mtk_wcn_soc_do_calibration() && trace == 23);
	trace = 0;
	fail = 3;
	assert(!mtk_wcn_soc_do_calibration() && trace == 23);
	trace = 0;
	fail = 2;
	gWiFiCalAddrOffset = 1;
	assert(mtk_wcn_soc_do_calibration() == -1 && trace == 2 && !gWiFiCalAddrOffset);
	trace = 0;
	reset = 1;
	fail = 0;
	assert(!mtk_wcn_soc_do_calibration() && trace == 1);
	trace = 0;
	fail = 1;
	assert(!mtk_wcn_soc_do_calibration() && trace == 123);
}

static unsigned char mem[0x500000], saved[sizeof(mem)];
enum { LOG = 0x58000, READY = LOG + 56, WIFI = LOG + 0x4080 };

static int prepare(int idle, int owned)
{
	static const uint32_t row[] = { 0x4080, 0x10000 };
	static const unsigned char empty[64];

	/* Готовность общая. Не публикуем её при подготовке только Wi-Fi. */
	if (!idle || !owned || memcmp(mem + LOG, empty, sizeof(empty)))
		return 0;
	memcpy(mem + LOG + 8, row, sizeof(row));
	memset(mem + WIFI, 0, 8);
	memset(mem + WIFI + 32, 0, 65536);
	return 1;
}

static void cold_log(void)
{
	memset(mem, 0xa5, sizeof(mem));
	memcpy(saved, mem, sizeof(mem));
	assert(!prepare(1, 1) && !memcmp(saved, mem, sizeof(mem)));
	memset(mem + LOG, 0, 64);
	memcpy(saved, mem, sizeof(mem));
	assert(!prepare(0, 1) && !prepare(1, 0) && !memcmp(mem, saved, sizeof(mem)));
	assert(prepare(1, 1));
	for (size_t i = 0; i < sizeof(mem); i++) {
		if (i >= LOG + 8 && i < LOG + 16)
			continue;
		int clear = (i >= WIFI && i < WIFI + 8) ||
			    (i >= WIFI + 32 && i < WIFI + 32 + 65536);

		assert(mem[i] == (clear ? 0 : saved[i]));
	}
	assert(memcmp(mem + READY, "EMIFWLOG", 8));
	assert(!prepare(1, 1));
	/* Контроль штатного обнуления на копии с непустым кольцом GPS. */
	memset(mem + LOG, 0, 0x30000);
	assert(mem[0x7c120] != saved[0x7c120]);
}

int main(void)
{
	calibration();
	cold_log();
	puts("V19_VM_COLD328 cold=cal_then_backup backup_failure=nonfatal address=unknown gps=preserved ready=0");
	return 0;
}
