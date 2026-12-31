// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

struct transfer {
	unsigned int base, capacity, received;
	unsigned int named_boot;
};

/* Числа моделируют адреса. Код не обращается к памяти LK. */
static int receive_image(struct transfer *t, unsigned int request, unsigned int actual)
{
	t->received = 0;
	if (!request || request > t->capacity || actual != request)
		return 0;
	t->received = actual;
	return 1;
}

/* Необходимые условия для данной копии. Совпадение адреса не доказывает
 * свежесть содержимого или исполнение обработчика. */
static int candidate(const struct transfer *t, unsigned int bytes)
{
	return t->named_boot == t->base && t->received == bytes;
}

int main(void)
{
	struct transfer t = {};
	unsigned int bytes, dt;
	FILE *f = fopen("/layout358", "r");

	assert(f && fscanf(f, "%u %u %u %u", &t.base, &t.capacity, &bytes, &dt) == 4);
	fclose(f);
	assert(dt < bytes && bytes < t.capacity && t.base <= UINT32_MAX - t.capacity);
	assert(receive_image(&t, bytes, bytes));
	assert(!candidate(&t, bytes));
	t.named_boot = t.base - 0x1000;
	assert(receive_image(&t, bytes, bytes) && !candidate(&t, bytes));
	t.named_boot = t.base;
	assert(receive_image(&t, bytes, bytes) && candidate(&t, bytes));
	assert(receive_image(&t, dt, dt) && !candidate(&t, bytes));
	assert(!receive_image(&t, bytes, bytes - 1) && !t.received);
	assert(receive_image(&t, t.capacity, t.capacity));
	assert(!receive_image(&t, t.capacity + 1, t.capacity + 1) && !t.received);
	puts("V358_MODEL_OK cases=7 actual_binding=unknown");
	return 0;
}
