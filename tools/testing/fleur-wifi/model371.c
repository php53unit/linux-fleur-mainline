// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

struct slots {
	uint8_t a, b;
};

enum action { NOT_B, KEEP_B, TRY_B, NO_PRIORITY, REQUEST_A, UNKNOWN };
enum outcome { CONFIRMED, LOST_COUNTER, LOST_DISABLE, LOST_PROMOTION, PART_UNKNOWN };

/* Только ветка согласованного выбора B. Вход следующего запуска задаёт
 * тест. Состояние после ошибки записи не выводим из копии в RAM. */
static enum action step(struct slots *saved, enum outcome outcome)
{
	struct slots next = *saved;
	unsigned int retry = (next.b >> 4) & 7;

	if (!((next.a | next.b) & 15))
		return NO_PRIORITY;
	if ((next.a & 15) >= (next.b & 15))
		return NOT_B;
	if (next.b & 128)
		return KEEP_B;
	if (retry) {
		next.b -= 16;
		if (outcome == LOST_COUNTER)
			return UNKNOWN;
		*saved = next;
		return TRY_B;
	}
	next.b = 0;
	if (outcome == LOST_DISABLE)
		return UNKNOWN;
	*saved = next;
	if (!(next.a & 15))
		return NO_PRIORITY;
	next.a |= 15;
	if (outcome == LOST_PROMOTION)
		return UNKNOWN;
	*saved = next;
	return outcome == PART_UNKNOWN ? UNKNOWN : REQUEST_A;
}

int main(void)
{
	struct slots s;
	unsigned int i;

	/* Отделяем последнюю попытку от следующего входа в preloader. */
	for (i = 1; i <= 7; i++) {
		s = (struct slots){0x8e, (i << 4) | 15};
		for (unsigned int n = i; n; n--) {
			assert(step(&s, CONFIRMED) == TRY_B);
			assert(s.a == 0x8e && s.b == ((n - 1) << 4 | 15));
		}
		assert(step(&s, CONFIRMED) == REQUEST_A);
		assert(s.a == 0x8f && !s.b);
	}
	s = (struct slots){0x8e, 0x8f};
	assert(step(&s, CONFIRMED) == KEEP_B && s.b == 0x8f);
	s.b = 0xff;
	assert(step(&s, CONFIRMED) == KEEP_B && s.b == 0xff);
	s.b = 0x1e;
	assert(step(&s, CONFIRMED) == NOT_B);
	s = (struct slots){0, 15};
	assert(step(&s, CONFIRMED) == NO_PRIORITY && !s.b);
	s = (struct slots){0x8e, 0x1f};
	assert(step(&s, LOST_COUNTER) == UNKNOWN && s.b == 0x1f);
	assert(step(&s, CONFIRMED) == TRY_B && s.b == 15);
	assert(step(&s, LOST_DISABLE) == UNKNOWN && s.b == 15);
	assert(step(&s, LOST_PROMOTION) == UNKNOWN && !s.b && s.a == 0x8e);
	s = (struct slots){0x8e, 15};
	assert(step(&s, PART_UNKNOWN) == UNKNOWN && s.a == 0x8f);
	/* Повышение приоритета A не устанавливает флаг успешной загрузки. */
	s = (struct slots){0x21, 15};
	assert(step(&s, CONFIRMED) == REQUEST_A && s.a == 0x2f);
	puts("V371_SLOTS_OK retry=1..7 faults=4 android=unverified");
	return 0;
}
