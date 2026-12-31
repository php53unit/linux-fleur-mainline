// SPDX-License-Identifier: GPL-2.0
#include <stdint.h>
#include <stdio.h>
#include <errno.h>
#include <unistd.h>
#include <sys/reboot.h>

typedef uint32_t u32;
struct reader67 { int calls, pulse, events; volatile u32 flags; };
struct guard61 { int unused; };
extern int check305(const void *);

static int snapshot67(struct reader67 *r, struct guard61 *g, void *a, u32 *bits, u32 *n)
{
	(void)g;
	(void)a;
	/* Модель возвращает восемь снимков. В случае 1 импульс целиком
	 * между снимками 4 и 5 и поэтому не попадает ни в один из них. */
	if (++r->calls == 5 && r->pulse == 2) {
		r->flags = 4;
		r->events++;
	}
	*bits = r->flags;
	*n = 6;
	return 0;
}

static void gap306(struct reader67 *r, int delay)
{
	if (r->calls == 4 && r->pulse == 1) {
		r->flags = 4;
		r->events++;
		usleep(delay / 2);
		r->flags = 0;
		usleep(delay / 2);
	} else {
		usleep(delay);
	}
}

#define usleep_range(lo, hi) gap306(r, lo)
#include "observe306.inc"

int main(void)
{
	uint64_t owner[32] = {};
	struct guard61 guard = {};

	if (getpid() != 1)
		return 1;
	for (int i = 0; i < 3; i++) {
		struct reader67 reader = { .pulse = i };
		u32 bits, reads;
		int rc = observe72(&reader, &guard, &bits, &reads);

		printf("PROBE306 case=%d rc=%d calls=%d events=%d state=%s owner=%d\n",
		       i, rc, reader.calls, reader.events, rc ? "unknown" : channel72(bits), check305(owner));
	}
	fflush(stdout);
	sleep(1);
	reboot(RB_POWER_OFF);
	return 1;
}
