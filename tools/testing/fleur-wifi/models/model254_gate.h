/* SPDX-License-Identifier: GPL-2.0-only */
struct lease46 {
	u64 epoch, token, serial;
	u32 reg, mask, uv, window_ms;
	bool exclusive, fenced, armed, rollback;
};

struct request48 {
	u64 serial;
	u32 reg, mask, uv, window_ms;
};

struct authority48 {
	int (*reserve)(const struct request48 *, struct lease46 *);
	int (*apply)(const struct lease46 *, bool);
};

static int reserve49(const struct authority48 *a, const struct request48 *req,
		     struct lease46 *p)
{
	int ret;

	if (!req || !p || !req->serial || req->reg != 0x1c58 || req->mask != 1 ||
	    req->uv != 1800000 || req->window_ms != 200)
		return -EINVAL;
	*p = (struct lease46){};
	ret = profile49();
	if (ret)
		return ret;
	if (!a || !a->reserve || !a->apply)
		return -EOPNOTSUPP;
	return a->reserve(req, p);
}
static u64 serial48;
static struct task_struct *caller48_254;

/* lock46_254 удерживается. Номер запроса не заменяет токен владельца. */
static int acquire48(const struct authority48 *a, struct lease46 *p)
{
	struct request48 req = {
		.reg = 0x1c58, .mask = BIT(0), .uv = 1800000, .window_ms = 200,
	};
	int ret;

	if (!a || !a->reserve || !a->apply || caller48_254 != current)
		return -EACCES;
	if (serial48 == U64_MAX)
		return -EOVERFLOW;
	req.serial = ++serial48;
	ret = reserve49(a, &req, p);
	if (ret)
		return ret;
	if (p->serial != req.serial || p->reg != req.reg || p->mask != req.mask ||
	    p->uv != req.uv || p->window_ms != req.window_ms || !p->rollback)
		return -EUCLEAN;
	return 0;
}

struct backend46 {
	const struct authority48 *authority;
	int (*arm)(struct lease46 *);
	int (*check)(const struct lease46 *);
	int (*expired)(const struct lease46 *);
	int (*finish)(const struct lease46 *);
};

struct owner46_254 {
	const struct backend46 *backend;
	struct lease46 lease;
	u64 last;
	bool held, blocked;
};

static DEFINE_MUTEX(lock46_254);
static struct owner46_254 owner46_254;

static int change46(bool on)
{
	struct owner46_254 *o = &owner46_254;
	const struct backend46 *b;
	struct lease46 *p = &o->lease;
	int ret;

	guard(mutex)(&lock46_254);
	b = o->backend;
	if (o->blocked)
		return -EUCLEAN;
	if (!b)
		return change50(on);
	if ((!b->authority && !b->arm) || !b->check || !b->finish)
		return -EACCES;
	if (o->held == on)
		return -EBUSY;
	if (on) {
		if (stable46(false))
			return -EBUSY;
		*p = (struct lease46){};
		if (b->authority)
			ret = acquire48(b->authority, p);
#ifdef MIEL_VCN_LAB
		else
			ret = b->arm(p);
#else
		else
			return -EACCES;
#endif
		if (ret == -EACCES)
			return ret;
		if (ret || !p->token || p->epoch <= o->last ||
		    p->reg != 0x1c58 || p->mask != BIT(0) ||
		    !p->exclusive || !p->fenced || !p->armed)
			goto fault;
		o->last = p->epoch;
	}
	/* После автономного возврата снимаем только голос Linux. Нужна
	 * квитанция того же поколения, одного нулевого EN недостаточно. */
	if (!on && b->expired && b->expired(p) == 1) {
		if (stable46(false) || b->finish(p))
			goto fault;
		o->held = false;
		return 0;
	}
	if (b->check(p) || stable46(!on) || b->check(p))
		goto fault;
	if (b->authority)
		ret = b->authority->apply(p, on);
#ifdef MIEL_VCN_LAB
	else
		ret = miel_vcn18_commit44(on);
#else
	else
		ret = -EACCES;
#endif
	if (ret)
		goto fault;
	if (stable46(on) || b->check(p))
		goto fault;
	if (!on && b->finish(p))
		goto fault;
	o->held = on;
	return 0;
fault:
	o->blocked = true;
	return -EUCLEAN;
}
