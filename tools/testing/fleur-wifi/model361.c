// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

struct record {
	uint32_t addr, size;
};

enum event { NO_WRITE, POPULATE, CLEANUP };

/* Учитываем только известные операции при одном запуске LK.
 * Достижимость событий и возврат из загрузчика модель не утверждает. */
static struct record transition(struct record boot, unsigned mode,
				enum event event, uint32_t size)
{
	if (mode == 99)
		return boot;
	if (event == POPULATE)
		return (struct record){0x4e000000, size};
	if (event == CLEANUP && boot.addr)
		return (struct record){0};
	return boot;
}

int main(void)
{
	struct record cold = {0}, boot;
	uint32_t base, limit, size, dt;

	assert(scanf("%u%u%u%u", &base, &limit, &size, &dt) == 4);
	assert(dt < size && size <= limit && limit == (128U << 20));
	boot = transition(cold, 99, POPULATE, size);
	assert(!boot.addr && !boot.size);
	boot = transition(cold, 2, NO_WRITE, size);
	assert(!boot.addr && !boot.size);
	boot = transition(cold, 0, POPULATE, size);
	assert(boot.addr == base && boot.size == size);
	boot = transition(boot, 99, POPULATE, size - 1);
	assert(boot.addr == base && boot.size == size);
	boot = transition(boot, 4, CLEANUP, size);
	assert(!boot.addr && !boot.size);
	boot = transition(boot, 99, NO_WRITE, size);
	assert(!boot.addr && !boot.size);
	puts("V361_MODEL_OK cases=6 persistence=unknown");
	return 0;
}
