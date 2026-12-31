/* SPDX-License-Identifier: GPL-2.0 */
#include "model249_gate.h"

struct sim249 {
	struct sp_pair p;
	u32 req, ack;
	int mode, writes, delays, calls;
};

static int allow249(struct sp_pair *p)
{
	return 0;
}

static u32 read249(struct sp_pair *p, enum sp_bank bank, u32 reg)
{
	struct sim249 *s = container_of(p, struct sim249, p);

	switch (reg) {
	case SP_CONFIG: return 1;
	case SP_CTL: return p->ctl;
	case SP_STA:
	case SP_STA2: return p->ctl == SP_ON ? BIT(1) : 0;
	case SP_PROT:
	case SP_PROT1: return s->req;
	case SP_ACK:
	case SP_ACK1: return s->ack;
	default: return 0;
	}
}

static void write249(struct sp_pair *p, enum sp_bank bank, u32 reg, u32 bit)
{
	struct sim249 *s = container_of(p, struct sim249, p);

	s->writes++;
	if (bank == SP_INFRA && reg == SP_SET1 && bit == BIT(18))
		s->req |= bit;
}

static bool accept249(struct sp_pair *p, u32 bit, bool on)
{
	struct sim249 *s = container_of(p, struct sim249, p);

	s->calls++;
	return s->mode != 2 && bit == BIT(18) && on;
}

static void delay249(struct sp_pair *p)
{
	struct sim249 *s = container_of(p, struct sim249, p);

	s->delays++;
}

static int run249(void)
{
	int i;

	for (i = 0; i < 6; i++) {
		/* ACK остаётся неизменным, меняются только условия подтверждения. */
		struct sim249 s = {
			.mode = i, .ack = i == 0 || i == 3 ? 0x50000 : BIT(18),
			.req = i == 5 ? BIT(18) : 0,
			.p = { .ctl = i ? SP_ON : SP_OFF, .allowed = allow249,
			       .read = read249, .write = write249, .delay = delay249,
			       .accepted = i == 1 || i == 5 ? NULL : accept249 },
		};
		int rc;

		s.p.prot = s.req;
		rc = sp_protect(&s.p, BIT(18), true);
		printk(KERN_INFO "V249_SET %d %d %d %d %d %d\n", i, rc, s.writes,
		       s.calls, s.delays, sp_settled(&s.p));
	}
	return 0;
}
