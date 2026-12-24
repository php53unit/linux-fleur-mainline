// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

enum route { NORMAL, EMPTY, OTHER, LENGTH_MISMATCH, MATCH_ONLY };

struct state {
	unsigned mode;
	uint32_t boot, length;
};

/* Сравнение длины — диагностическая проверка модели.
 * При continue не предполагаем ни возврата, ни заполнения boot. */
static enum route inspect(struct state *s, int resume, uint32_t ram, uint32_t size)
{
	if (resume) {
		s->mode = 0;
		return NORMAL;
	}
	if (!s->boot)
		return EMPTY;
	if (s->boot != ram)
		return OTHER;
	return s->length == size ? MATCH_ONLY : LENGTH_MISMATCH;
}

int main(void)
{
	struct state cold = {99, 0, 0}, prior;
	uint32_t ram, limit, size, dt;

	assert(scanf("%u%u%u%u", &ram, &limit, &size, &dt) == 4);
	assert(ram == 0x4e000000 && dt < size && size <= limit);
	assert(inspect(&cold, 0, ram, size) == EMPTY);
	assert(inspect(&cold, 1, ram, size) == NORMAL && !cold.mode);
	prior = (struct state){99, ram + 4096, size};
	assert(inspect(&prior, 0, ram, size) == OTHER);
	prior.boot = ram;
	assert(inspect(&prior, 0, ram, size - 1) == LENGTH_MISMATCH);
	assert(inspect(&prior, 0, ram, size) == MATCH_ONLY);
	assert(inspect(&prior, 1, ram, size) == NORMAL && !prior.mode);
	puts("V363_MODEL_OK cases=6 temporary_boot=unverified");
	return 0;
}
