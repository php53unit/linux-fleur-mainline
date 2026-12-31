// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

enum result { PANIC_SILENT, PANIC_LOGGED, SAME_ADDRESS, OTHER_ADDRESS };

/* Различаем вывод сообщения о NULL и общий фатальный выход.
 * Ненулевой адрес не доказывает успешную загрузку. */
static enum result parse(uint32_t download, uint32_t boot, int log_null)
{
	if (!boot)
		return log_null ? PANIC_LOGGED : PANIC_SILENT;
	return boot == download ? SAME_ADDRESS : OTHER_ADDRESS;
}

static unsigned reboot_mode(unsigned previous, uint16_t value)
{
	return value & (1U << 13) ? 99 : previous;
}

int main(void)
{
	uint32_t base, limit, size, dt;

	assert(scanf("%u%u%u%u", &base, &limit, &size, &dt) == 4);
	assert(dt < size && size <= limit && base == 0x4e000000);
	assert(reboot_mode(2, 0x2000) == 99);
	assert(reboot_mode(2, 0xdfff) == 2);
	assert(parse(base, 0, 0) == PANIC_SILENT);
	assert(parse(base, 0, 1) == PANIC_LOGGED);
	assert(parse(base, base, 1) == SAME_ADDRESS);
	assert(parse(base, base + 4096, 1) == OTHER_ADDRESS);
	puts("V362_MODEL_OK cases=6 null_boot=panic");
	return 0;
}
