/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/regulator/consumer.h>
#include <linux/sched.h>

struct vote44 {
	struct regulator *supply;
	struct rail32 *rail;
	struct regulator_dev *backend;
	bool voted;
	unsigned int enables, disables;
};

/* Только синхронный вызов из Regulator Core в задаче инициатора.
 * Другие задачи не разыменовывают указатель на временный сеанс. */
static DEFINE_MUTEX(vote_lock44);
static struct task_struct *voter44;
static struct vote44 *pending44;
static bool direction44;

static int commit44(bool on)
{
	struct vote44 *v;

	if (READ_ONCE(voter44) != current || in_interrupt())
		return -EACCES;
	v = pending44;
	if (!v || direction44 != on || v->voted == on)
		return -EPERM;
	pending44 = NULL;
	if (on)
		v->enables++;
	else
		v->disables++;
	return transition40(v->rail, v->backend, on);
}

static int binding44(struct regulator *supply, void *marker)
{
	return marker && regulator_get_drvdata(supply) == marker ? 0 : -ENODEV;
}

static int request44(struct vote44 *v, bool on)
{
	int ret = -EBUSY;

	if (binding44(v->supply, miel_vcn18_commit44))
		return -ENODEV;
	if (!mutex_trylock(&vote_lock44))
		return -EBUSY;
	if (v->voted == on || regulator_is_enabled(v->supply) != !on)
		goto out;
	if (on) {
		ret = regulator_set_voltage(v->supply, 1800000, 1800000);
		if (ret)
			goto out;
		if (regulator_get_voltage(v->supply) != 1800000) {
			ret = -ERANGE;
			goto out;
		}
	}
	pending44 = v;
	direction44 = on;
	WRITE_ONCE(voter44, current);
	ret = on ? regulator_enable(v->supply) : regulator_disable(v->supply);
	WRITE_ONCE(voter44, NULL);
	/* Ядро могло учесть запрос без физического перехода на общей линии. */
	if (!ret) {
		v->voted = on;
		if (pending44 || v->rail->held != on || regulator_is_enabled(v->supply) != on)
			ret = -EUCLEAN;
	}
	pending44 = NULL;
out:
	mutex_unlock(&vote_lock44);
	return ret;
}
