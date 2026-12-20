/* SPDX-License-Identifier: GPL-2.0-only */
#include <linux/workqueue.h>

struct restore47 {
	struct delayed_work work;
	struct mutex lock;
	struct regulator *rail;
	bool blocked;
	int result;
};

static void restore47_work(struct work_struct *work)
{
	struct restore47 *r = container_of(to_delayed_work(work), struct restore47, work);
	int ret;

	guard(mutex)(&r->lock);
	if (!r->rail)
		return;
	{
		guard(mutex)(&lock46);
		restore_task50 = current;
	}
	ret = sim251_disable(r->rail);
	{
		guard(mutex)(&lock46);
		restore_task50 = NULL;
		close50();
	}
	if (!ret) {
		/* Снятие голоса Linux ещё не подтверждает EN=STB=0. */
		if (sim251_is_enabled(r->rail) != 0 || stable46(false))
			ret = -EUCLEAN;
		sim251_put(r->rail);
		r->rail = NULL;
	}
	if (ret) {
		/* При неснятом голосе сохраняем ссылку. Повтор вслепую запрещён. */
		r->blocked = true;
		r->result = ret;
		pr_err("miel: VCN18 restore failed %d\n", ret);
	} else if (r->result == -EINPROGRESS) {
		r->result = 0;
	}
}

static int start47(struct device *dev, struct restore47 *r)
{
	struct regulator *v;
	int ret;

	guard(mutex)(&r->lock);
	if (r->blocked)
		return -EUCLEAN;
	if (r->rail || work_busy(&r->work.work))
		return -EBUSY;
	{
		guard(mutex)(&lock46);
		if (owner46.blocked || owner46.held)
			return -EACCES;

	}
	/* Не принимаем чужой запрос за собственный голос. Исключительность
	 * Linux не заменяет разрешения PMIC на конкретное поколение. */
	if (stable46(false))
		return -EBUSY;
	v = sim251_get_exclusive(dev, "vcn18");
	if (IS_ERR(v))
		return PTR_ERR(v);
	if (sim251_get_drvdata(v) != miel_vcn18_commit44 ||
	    sim251_get_voltage(v) != 1800000 || sim251_is_enabled(v) != 0 ||
	    stable46(false)) {
		ret = -EBUSY;
		goto put;
	}
	{
		guard(mutex)(&lock46);
		if (!owner46.backend) {
			ret = open50(dev);
			if (ret)
				goto put;
		}
	}
	/* Работник ждёт этот mutex. Клиент после включения уже не нужен. */
	if (!schedule_delayed_work(&r->work, msecs_to_jiffies(200))) {
		ret = -EBUSY;
		goto put;
	}
	{
		guard(mutex)(&lock46);
		if (caller48) {
			cancel_delayed_work(&r->work);
			ret = -EBUSY;
			goto put;
		}
		caller48 = current;
	}
	ret = sim251_enable(v);
	{
		guard(mutex)(&lock46);
		caller48 = NULL;
	}
	if (ret) {
		cancel_delayed_work(&r->work);
		r->blocked = true;
		goto put;
	}
	r->rail = v;
	r->result = -EINPROGRESS;
	if (sim251_is_enabled(v) != 1 || stable46(true)) {
		r->blocked = true;
		r->result = -EUCLEAN;
		mod_delayed_work(system_wq, &r->work, 0);
		return -EUCLEAN;
	}
	return 0;
put:
	{
		guard(mutex)(&lock46);
		close50();
	}
	sim251_put(v);
	r->result = ret;
	return ret;
}
