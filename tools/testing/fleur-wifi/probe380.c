// SPDX-License-Identifier: GPL-2.0-only
/* Только виртуальная машина. Все обращения sp_pair работают с полями RAM. */
#include <linux/module.h>
#include "scpsys333.inc"

enum proof380 {
	OWNER = BIT(0), RESET_HELD = BIT(1), QUIET_GPS_DMA = BIT(2),
	FENCE = BIT(3), RESTORE = BIT(4), RAIL_CLOCK = BIT(5),
	PROOF = GENMASK(5, 0)
};
enum fault380 { OK, LOST, NO_ACK, NO_STA2, STUCK_OFF, DROP_OWNER, FULL };
struct model {
	struct sp_pair sp;
	enum fault380 fault;
	u32 ctl, prot, cg, proof;
	unsigned int writes;
	bool exposed, bad;
};

#define model_of(p) container_of(p, struct model, sp)

static int allowed(struct sp_pair *p)
{
	struct model *m = model_of(p);

	return m->proof != PROOF || (m->fault == DROP_OWNER && m->writes >= 2);
}

static bool accepted(struct sp_pair *p, u32 bit, bool on)
{
	return true;
}

static void delay(struct sp_pair *p) {}

static u32 read380(struct sp_pair *p, enum sp_bank bank, u32 off)
{
	struct model *m = model_of(p);

	lockdep_assert_held(&p->lock);
	if (bank == SP_SPM) {
		switch (off) {
		case SP_CONFIG: return 1;
		case SP_CTL: return m->ctl;
		case SP_STA2:
			if (m->fault == NO_STA2)
				return 0;
			fallthrough;
		case SP_STA:
			return (m->ctl & 12) == 12 ||
			       (m->fault == STUCK_OFF && m->writes >= 4) ? BIT(1) : 0;
		}
	} else {
		switch (off) {
		case SP_CG_STA: return m->cg;
		case SP_PROT: case SP_ACK: return m->prot & SP_CHANNELS;
		case SP_PROT1: return m->prot & BIT(18);
		case SP_ACK1:
			if (m->fault == NO_ACK || (m->fault == LOST && m->writes >= 3))
				return 0;
			return m->prot & BIT(18);
		}
	}
	m->bad = true;
	return U32_MAX;
}

static void write380(struct sp_pair *p, enum sp_bank bank, u32 off, u32 v)
{
	struct model *m = model_of(p);

	m->writes++;
	if (bank == SP_SPM && off == SP_CTL) {
		if ((v & SP_OFF) != SP_OFF || (v & BIT(0)))
			m->exposed = true;
		m->ctl = v;
	} else if (bank == SP_INFRA && (off == SP_CG_SET || off == SP_CG_CLR) &&
		   v == SP_CCIF) {
		m->cg = off == SP_CG_SET ? v : 0;
	} else if (bank == SP_INFRA && (off == SP_CLR || off == SP_CLR1)) {
		m->exposed = true;
		m->prot &= ~v;
	} else {
		m->bad = true;
	}
}

/* Проверяем лишь два статуса SPM. sp_settled предполагает SP_ON или
 * SP_OFF, поэтому в промежуточной точке проверяем защиту отдельно. */
static int isolated(struct sp_pair *p)
{
	int rc = sp_gate(p, false);

	if (!rc)
		rc = sp_control(p, BIT(2), true);
	if (!rc)
		rc = sp_control(p, BIT(3), true);
	if (!rc)
		rc = sp_wait(p, 0, true);
	if (!rc && (p->ctl != (SP_OFF | 12) || sp_protection(p, true) != SP_ALL))
		rc = -ESTALE;
	if (!rc)
		rc = sp_domain(p, false);
	if (!rc)
		rc = sp_gate(p, true);
	/* При потере подтверждения не имитируем успешное восстановление. */
	if (rc)
		p->blocked = true;
	return rc;
}

static int trial(enum fault380 fault, unsigned int proof, int expected, unsigned int writes)
{
	struct model m = {
		.sp = { .allowed = allowed, .accepted = accepted, .delay = delay,
			.read = read380, .write = write380, .ctl = SP_OFF,
			.prot = SP_ALL, .gated = true },
		.ctl = SP_OFF, .prot = SP_ALL, .cg = SP_CCIF, .fault = fault, .proof = proof,
	};
	int rc;

	mutex_init(&m.sp.lock);
	guard(mutex)(&m.sp.lock);
	/* Отрицательный контроль показывает снятие защиты полным путём v333. */
	if (fault == FULL) {
		if (sp_gate(&m.sp, false) || sp_domain(&m.sp, true) || m.bad ||
		    !m.exposed || m.prot || m.ctl != SP_ON)
			return -EINVAL;
		return 0;
	}
	rc = isolated(&m.sp);
	if (rc != expected || m.writes != writes || m.exposed || m.bad ||
	    m.prot != SP_ALL || !!rc != m.sp.blocked)
		return -EINVAL;
	if (!rc && (m.ctl != SP_OFF || m.cg != SP_CCIF || sp_settled(&m.sp)))
		return -EINVAL;
	return 0;
}

static int __init probe380_init(void)
{
	unsigned int proof;

	if (!of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;
	for (proof = 0; proof < PROOF; proof++)
		if (trial(OK, proof, -EACCES, 0))
			return -EINVAL;
	if (trial(OK, PROOF, 0, 6) || trial(FULL, PROOF, 0, 0) ||
	    trial(NO_ACK, PROOF, -ESTALE, 0) || trial(LOST, PROOF, -ESTALE, 3) ||
	    trial(NO_STA2, PROOF, -ETIMEDOUT, 3) ||
	    trial(STUCK_OFF, PROOF, -ETIMEDOUT, 5) ||
	    trial(DROP_OWNER, PROOF, -EACCES, 2))
		return -EINVAL;
	pr_info("V380_MODEL denied=63 isolated=restored full=exposed faults=5\n");
	return 0;
}
module_init(probe380_init);
MODULE_DESCRIPTION("Fleur isolated CONNSYS domain model for QEMU virt");
MODULE_LICENSE("GPL");
