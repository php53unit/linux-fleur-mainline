// SPDX-License-Identifier: GPL-2.0
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/reboot.h>
#include <unistd.h>

/* Только для проверенной сборки v65. Смещения взяты из evidence56. */
extern _Bool evidence56(const void *);
static unsigned char ctrl[3072] __attribute__((aligned(16)));
static uint64_t bus = 1;

static void put(unsigned int offset, uint64_t value)
{
	memcpy(ctrl + offset, &value, sizeof(value));
}

static void setup(uint64_t seq)
{
	memset(ctrl, 0, sizeof(ctrl));
	put(2696, (uintptr_t)&bus);
	put(2480, 7);
	put(2552, 7);
	put(2632, 7);
	put(2656, 7);
	put(2640, seq);
	put(2664, seq);
	put(2968, seq);
	put(2648, 9);
	ctrl[2616] = 2;
}

int main(void)
{
	static const struct { int offset, value; } cases[] = {
		{264, 1}, {2691, 1}, {2696, 0}, {2552, 0}, {2480, 8},
		{2632, 8}, {2640, 5}, {2648, 0}, {2656, 8}, {2664, 5},
		{2968, 5}, {2621, 1}, {2624, 1}, {2628, 1}, {2620, 1},
		{2616, 0},
	};
	unsigned int denied = 0;

	if (getpid() != 1)
		return 1;
	setup(4);
	printf("PROBE303 valid=%d\n", evidence56(ctrl));
	for (unsigned int i = 0; i < sizeof(cases) / sizeof(*cases); i++) {
		setup(4);
		if (cases[i].offset == 2696)
			put(2696, 0);
		else
			ctrl[cases[i].offset] = cases[i].value;
		denied += !evidence56(ctrl);
	}
	setup(4);
	bus = 0;
	printf("PROBE303 denied=%u missing_fresh=%d\n", denied, evidence56(ctrl));
	bus = 1;
	setup(0);
	printf("PROBE303 equal_zero_seq=%d\n", evidence56(ctrl));
	fflush(stdout);
	usleep(150000);
	reboot(RB_POWER_OFF);
	return 1;
}
