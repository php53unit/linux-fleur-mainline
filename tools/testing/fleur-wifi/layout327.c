// SPDX-License-Identifier: GPL-2.0-only
/* Только обычная память процесса ARM64. Файлы используются как данные. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define GPS 0x400000
#define LOG 0x58000
#define DUMP_END 0x150000
static unsigned char ram[0x500000], file[0x500000];
static struct range { size_t start, end; } used[4];
static unsigned int count;

static uint32_t le(const unsigned char *p, size_t n)
{
	uint32_t v = 0;

	while (n)
		v = (v << 8) | p[--n];
	return v;
}

static size_t load(const char *name)
{
	FILE *f = fopen(name, "rb");
	size_t size;

	assert(f);
	size = fread(file, 1, sizeof(file), f);
	assert(feof(f) && !ferror(f));
	assert(!fclose(f));
	return size;
}

static int fits(size_t start, size_t size)
{
	/* Журнал и следующий за ним дамп исключаем целиком. */
	if (!size || start >= GPS || size > GPS - start ||
	    (start < DUMP_END && start + size > LOG))
		return 0;
	for (unsigned int i = 0; i < count; i++)
		if (start < used[i].end && start + size > used[i].start)
			return 0;
	return 1;
}

static void place(size_t start, const unsigned char *data, size_t size)
{
	static const size_t offsets[] = { 0, 0x2a0000, 0x2f0000, 0x386000 };

	assert(count < 4 && start == offsets[count] && fits(start, size));
	used[count++] = (struct range){ start, start + size };
	memcpy(ram + start, data, size);
	assert(!memcmp(ram + start, data, size));
}

static int cal(const unsigned char *event, size_t n)
{
	size_t bt;

	if (n < 18 || event[0] != 2 || event[1] != 0x14 ||
	    le(event + 2, 2) != n - 4 || event[4] || event[5] != 3)
		return 0;
	bt = le(event + 6, 2);
	if (bt != n - 18 || le(event + 8 + bt, 2) != 8)
		return 0;
	return fits(le(event + 10 + bt, 4), le(event + 14 + bt, 4));
}

/* Модель повторного использования. Старые указатели допустимо сбрасывать
 * только при подтверждённом покое писателей и согласованной таблице. */
static int wifi_log(int idle)
{
	static const uint32_t table[] = {
		0x40, 0x4000, 0x4080, 0x10000, 0x140c0, 0x10000, 0x24100, 0x8000
	};

	if (!idle || memcmp(ram + LOG, table, sizeof(table)))
		return 0;
	memset(ram + LOG + table[2], 0, 8);
	memset(ram + LOG + table[2] + 32, 0, table[3]);
	return 1;
}

static void log_test(void)
{
	static unsigned char saved[0x30000];
	static const uint32_t sizes[] = { 16384, 65536, 65536, 32768 };
	size_t base = 64;

	memset(ram + LOG, 0xa5, sizeof(saved));
	assert(!wifi_log(1));
	for (unsigned int i = 0; i < 4; i++) {
		uint32_t row[] = { base, sizes[i] };

		memcpy(ram + LOG + 8 * i, row, sizeof(row));
		base += sizes[i] + 64;
	}
	memcpy(saved, ram + LOG, sizeof(saved));
	assert(!wifi_log(0) && !memcmp(saved, ram + LOG, sizeof(saved)));
	ram[LOG + 24] ^= 1;
	assert(!wifi_log(1));
	ram[LOG + 24] ^= 1;
	assert(!memcmp(saved, ram + LOG, sizeof(saved)));
	assert(wifi_log(1));
	for (size_t i = 0; i < sizeof(saved); i++) {
		int wifi = (i >= 0x4080 && i < 0x4088) || (i >= 0x40a0 && i < 0x140a0);

		assert(ram[LOG + i] == (wifi ? 0 : saved[i]));
	}
	/* Контроль штатной полной очистки на той же копии. */
	memset(ram + LOG, 0, sizeof(saved));
	assert(ram[0x7c120] == 0 && saved[0x24120] == 0xa5);
}

static void load_profile329(const char *suffix)
{
	char name[96];
	size_t size, pos = 0;
	static const uint32_t cases[][2] = {
		{ 0x200000, 64 }, { LOG - 1, 2 }, { GPS - 1, 2 }, { GPS, 1 },
		{ 0x2a0000, 1 }, { 0x88000, 4 }, { UINT32_MAX, 2 }, { 0x200000, 0 }
	};
	unsigned char event[20] = { 2, 0x14, 16, 0, 0, 3, 2, 0, 0, 0, 8 };

	count = 0;
	for (int i = 0; i < 2; i++) {
		snprintf(name, sizeof(name), "soc2_2_ram_%s_%s_hdr.bin", i ? "wifi" : "mcu", suffix);
		size = load(name);
		assert(size > 48 && file[24] == 17 && file[31] == (i ? 3 : 4));
		/* launcher обнуляет младший байт, WMT использует 24 бита. */
		place(le(file + 24, 3) & 0xffff00, file + 48, size - 48);
	}
	snprintf(name, sizeof(name), "WIFI_RAM_CODE_soc2_2_%s.bin", suffix);
	size = load(name);
	assert(size > 376);
	for (int i = 0; i < 5; i++) {
		const unsigned char *desc = file + size - 236 + 40 * i;
		size_t len = le(desc + 20, 4);

		assert(len <= size - 376 - pos);
		if ((desc[24] & 0xc0) == 0x80)
			place(le(desc + 16, 4) - 0xf0000000U, file + pos, len);
		pos += len;
	}
	assert(pos == size - 376 && count == 4);
	for (size_t i = 0; i < 8; i++) {
		memcpy(event + 12, cases[i], 8); /* Гость ARM64 little-endian. */
		assert(cal(event, sizeof(event)) == (i == 0));
	}
	memcpy(event + 12, cases[0], 8);
	assert(!cal(event, sizeof(event) - 1));
	event[10] = 7;
	assert(!cal(event, sizeof(event)));
}

static void profile(const char *suffix)
{
	memset(ram, 0xa5, sizeof(ram));
	load_profile329(suffix);
	for (size_t i = 0; i < sizeof(ram); i++)
		if ((i >= LOG && i < DUMP_END) || i >= GPS)
			assert(ram[i] == 0xa5);
	printf("LAYOUT327 %s ends=%zx,%zx,%zx,%zx\n", suffix, used[0].end,
	       used[1].end, used[2].end, used[3].end);
}

int main(void)
{
	profile("2_1");
	profile("2a_1");
	log_test();
	puts("V19_VM_LAYOUT327 profiles=2 writes=8 cal=10 log=wifi_only gps=preserved");
	return 0;
}
