// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

#define BASE 0x4e000000U
#define LIMIT (128U << 20)

struct record {
	uint32_t addr, size;
};

static struct record populate(uint32_t size)
{
	if (size > LIMIT)
		return (struct record){0, 0};
	return (struct record){BASE, size};
}

/* Парсер получает r0 из cmd_boot, но затем берёт адрес из таблицы.
 * Совпадение длины проверяем только в модели для сравнения состояний. */
static uint32_t parser_source(uint32_t r0, struct record boot)
{
	r0 = boot.addr;
	return r0;
}

int main(void)
{
	struct record boot = {0};
	uint32_t base, capacity, size, dt;

	assert(scanf("%u%u%u%u", &base, &capacity, &size, &dt) == 4);
	assert(base == BASE && capacity == LIMIT && dt < size && size <= LIMIT);
	assert(!parser_source(base, boot));
	boot = populate(size);
	assert(parser_source(base, boot) == base && boot.size == size);
	assert(parser_source(base + 4096, boot) == base);
	boot = populate(size - 1);
	assert(parser_source(base, boot) == base && boot.size != size);
	boot = populate(LIMIT);
	assert(boot.addr == BASE && boot.size == LIMIT);
	boot = populate(LIMIT + 1);
	assert(!boot.addr && !boot.size);
	puts("V360_MODEL_OK cases=6 runtime_binding=unknown");
	return 0;
}
