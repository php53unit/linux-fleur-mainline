/* SPDX-License-Identifier: GPL-2.0-only */
static bool clean58(struct port58 *p)
{
	return p->owns(p) && p->drained(p) && p->owns(p) && idle245(p);
}
static int gate245(struct port58 *p, u32 token)
{
	if (!p || !token || !p->owns || !p->drained || !p->begin ||
	    !p->box[0] || !p->box[1] || !p->box[2] || !p->set[0] || !p->set[1] || !p->clr)
		return -EINVAL;
	if (atomic_xchg(&p->used, 1))
		return -EALREADY;
	p->restored = false;
	if (!clean58(p) || state58(p) != 0)
		return -EBUSY;
	return 0;
}
