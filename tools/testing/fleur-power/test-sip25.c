// SPDX-License-Identifier: GPL-2.0-only
/* Тот же выбор SiP, что в ядре. Оба вызова заменены моделью. */
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>

#include "miel-cpuhp.h"

static unsigned int calls, arg, fid, fail_at, off;

static bool is_off(unsigned int cpu)
{
	return off & (1U << cpu);
}

static long record(unsigned int id, unsigned int target)
{
	assert(!calls);
	arg = target;
	fid = id;
	calls++;
	return calls == fail_at ? -EIO : 0;
}

static void check(unsigned int cpu, unsigned long online, unsigned int stopped,
		  unsigned int failure, long status, unsigned int expected)
{
	off = stopped;
	calls = 0;
	fail_at = failure;
	assert(miel_power_down(cpu, online, is_off, record) == status);
	assert(calls == expected);
	if (calls)
		assert(fid == 0xc2000212U && arg == cpu);
}

int main(void)
{
	for (unsigned int cpu = 0; cpu < 8; cpu++) {
		int cluster = cpu >= 6;
		unsigned int mask = cluster ? 0xc0 : 0x3f;

		assert(miel_cpu_layout(cpu, cpu << 8, cluster, mask));
		assert(!miel_cpu_layout(cpu, cpu << 8, !cluster, mask));
		assert(!miel_cpu_layout(cpu, cpu << 8, cluster, mask ^ 1));
		assert(!miel_cpu_layout(cpu, (cpu << 8) + 1, cluster, mask));
	}
	assert(!miel_cpu_layout(8, 0x800, 1, 0xc0));
	check(7, 0x7f, 0x80, 0, 0, 1);
	check(6, 0x3f, 0xc0, 0, 0, 1);
	check(6, 0xbf, 0x40, 0, 0, 1);
	check(7, 0x3f, 0xc0, 0, 0, 1);
	for (unsigned int cpu = 1; cpu < 6; cpu++)
		check(cpu, (1U << cpu) - 1, 1U << cpu, 0, 0, 1);
	check(0, 0xfe, 1, 0, -EBUSY, 0);
	check(8, 0xff, 0, 0, -EBUSY, 0);
	check(7, 0xff, 0x80, 0, -EBUSY, 0);
	check(7, 0x7f, 0, 0, -EBUSY, 0);
	check(7, 0x7e, 0x80, 0, -EBUSY, 0);
	check(7, 0x17f, 0x80, 0, -EBUSY, 0);
	check(6, 0x3f, 0x40, 0, 0, 1);
	check(6, 0x3f, 0xc0, 1, -EIO, 1);
	check(7, 0x7f, 0x80, 1, -EIO, 1);
	puts("SIP25_OK");
	return 0;
}
