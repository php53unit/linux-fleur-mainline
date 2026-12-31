// SPDX-License-Identifier: GPL-2.0-only
/* Только PID 1 в virt. Нет интерфейсов для изменения MPU или питания. */
#include <stdint.h>
#include <stdio.h>
#include <sys/reboot.h>
#include <unistd.h>

enum evidence {
	CONTROL = 1, FRESH = 2, IDLE = 4,
	POOL27 = 8, OWNER27 = 16, INITIAL27 = 32, GPS_SAFE = 64,
	POOL18 = 128, OWNER18 = 256, INITIAL18 = 512, DMA_SPAN = 1024,
	VERIFY27 = 2048, VERIFY18 = 4096, LOCK18 = 8192,
	LIMIT = 16384
};

enum result { PREP27 = 1, PREP18 = 2, EMI_COMPLETE = 4 };

static unsigned int evaluate(unsigned int e)
{
	/* Свидетельства одного сеанса. Исходное состояние подтверждается
	 * до настройки, а VERIFY относится к контрольному чтению после неё. */
	const unsigned int common = CONTROL | FRESH | IDLE;
	const unsigned int conn = common | POOL27 | OWNER27 | INITIAL27 | GPS_SAFE;
	const unsigned int wifi = common | POOL18 | OWNER18 | INITIAL18 | DMA_SPAN;
	const unsigned int post = VERIFY27 | VERIFY18 | LOCK18;
	unsigned int result = 0;

	if ((e & conn) == conn)
		result |= PREP27;
	if ((e & wifi) == wifi)
		result |= PREP18;
	if (result == (PREP27 | PREP18) && (e & post) == post)
		result |= EMI_COMPLETE;
	return result;
}

struct region {
	uint32_t sa, ea, apc0, apc1;
};

static int verified(struct region r, uint64_t base, unsigned int mib)
{
	/* Страницы по 64 КиБ от начала DRAM, конечная страница включена.
	 * Бит 31 не входит в права и не заменяет независимый LOCK18. */
	uint64_t first = (base - 0x40000000ULL) >> 16;

	return base >= 0x40000000ULL && !(base & 0xffffff) &&
	       base <= 0xc0000000ULL - ((uint64_t)mib << 20) &&
	       r.sa == first && r.ea == first + 16 * mib - 1 &&
	       (r.apc0 & 0x7fffffff) == 0xb6da28 && r.apc1 == 0xb6db6d;
}

static int check_ranges(void)
{
	/* Синтетические адреса. Шесть МиБ в модели разбиты на 4 + 2 МиБ. */
	const uint64_t conn = 0x70000000, wifi = 0x72000000;
	const struct region r27 = { 0x3000, 0x304f, 0xb6da28, 0xb6db6d };
	const struct region r18 = { 0x3200, 0x325f, 0xb6da28, 0xb6db6d };
	const struct region zero = { 0 };
	unsigned int n, pass = 0;

	if (verified(zero, conn, 5) || verified(zero, wifi, 6))
		return 1;
	for (n = 0; n < 9; n++) {
		struct region a = r27, b = r18;
		uint64_t second = wifi + (4ULL << 20);
		unsigned int e = (LIMIT - 1) & ~(VERIFY27 | VERIFY18 | DMA_SPAN);

		switch (n) {
		case 1: a.ea--; break;
		case 2: b.sa++; break;
		case 3: a.apc0 ^= 1; break;
		case 4: b.apc1 ^= 1; break;
		case 5: second += 65536; break;
		case 6: second -= 65536; break;
		case 7: b.apc0 |= 1U << 31; e &= ~LOCK18; break;
		case 8: b.ea++; break;
		}
		if (verified(a, conn, 5))
			e |= VERIFY27;
		if (verified(b, wifi, 6))
			e |= VERIFY18;
		if (second == wifi + (4ULL << 20))
			e |= DMA_SPAN;
		if (!!(evaluate(e) & EMI_COMPLETE) != (n == 0))
			return 1;
		pass++;
	}
	printf("V379_RANGES cases=%u zero=blocked\n", pass);
	return 0;
}

static int check(void)
{
	unsigned int e, count27 = 0, count18 = 0, both = 0, complete = 0;
	const unsigned int all = LIMIT - 1;

	/* Только контроль AP подтверждён кадром. Нулевые слова не дают
	 * ни владения, ни свидетельства отсутствия транзакций. */
	if (evaluate(CONTROL) || evaluate(all ^ GPS_SAFE) != PREP18 ||
	    evaluate(all ^ DMA_SPAN) != PREP27 ||
	    evaluate(all ^ LOCK18) != (PREP27 | PREP18))
		return 1;
	for (e = 0; e < LIMIT; e++) {
		unsigned int r = evaluate(e);

		count27 += !!(r & PREP27);
		count18 += !!(r & PREP18);
		both += (r & 3) == 3;
		complete += !!(r & EMI_COMPLETE);
		if ((r & EMI_COMPLETE) && e != all)
			return 1;
		if (!(e & FRESH) && r)
			return 1;
	}
	/* По семь условий на путь и одиннадцать на их объединение. */
	if (count27 != 128 || count18 != 128 || both != 8 || complete != 1)
		return 1;
	puts("V379_MODEL cases=16384 prep27=128 prep18=128 both=8 complete=1");
	puts("V379_BASELINE control31=match prep27=0 prep18=0 writes=0 power=denied");
	return 0;
}

int main(void)
{
	if (getpid() != 1)
		return 1;
	if (check_ranges() || check())
		puts("V379_FAIL");
	fflush(stdout);
	return reboot(RB_POWER_OFF);
}
