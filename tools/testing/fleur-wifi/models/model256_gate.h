/* SPDX-License-Identifier: GPL-2.0-only */
enum target256 { CONN, GPS, WIFI, BANKS };
#define ALL_BANKS ((1U << BANKS) - 1)
enum operation256 { HIGH, LOW, CLEAR };
enum phase256 { NEW, READY, HALF, VERIFIED, UNWIND, RESTORED, STOPPED };
enum fault256 {
	OK, REJECT, NO_EFFECT, TORN, LOST_ACK, BAD_READ, DRIFT, REVOKE,
	HIDDEN_LOCK, BAD_APC, EPOCH_CHANGE, STALE_PAIR, LOST_PAUSE, REJECT_CHANGED,
	CLEAR_ECHO, CUT_APC1, CUT_SA, LOCK_RACE, APC_RACE, STALE_ZERO, LOST_PROOF
};

struct words256 {
	u32 sa, ea, apc[2];
};

/* Признаки пустоты, блокировки и поколения задаёт стенд независимо
 * от 12 видимых слов. На Redmi снимок v7 их не содержит. */
struct state256 {
	struct words256 bank[BANKS];
	u32 empty, locked, epoch;
};

struct ram256 {
	struct state256 live, grant;
	u32 owned;
	bool paused, evidence, reversible;
	bool busy, blocked, handed_off;
	/* Внутренняя защита контроллера не входит в снимок клиента. */
	bool private_lock;
	unsigned int calls, reads, fail_at;
	enum fault256 fault256;
	enum operation256 last;
};

static struct words256 policy256(u64 base, u64 size)
{
	struct words256 w = {
		.sa = (base - SZ_1G) / SZ_64K,
		.ea = (base - SZ_1G + size - 1) / SZ_64K,
	};
	unsigned int d;

	for (d = 0; d < 16; d++)
		if (d != 0 && d != 2)
			w.apc[d / 8] |= 5U << (3 * (d % 8));
	return w;
}

struct witness256 {
	struct state256 sample;
	u32 owners;
	bool private_clear, empty_known, paused, reversible;
};

static bool visible_lock256(const struct state256 *s)
{
	return s->locked || ((s->bank[CONN].apc[0] | s->bank[GPS].apc[0] |
			      s->bank[WIFI].apc[0]) & BIT(31));
}

static int admit256(struct ram256 *m, const struct witness256 *w)
{
	if (!m->handed_off || m->blocked || m->busy || m->grant.epoch || !m->live.epoch)
		return -EPERM;
	if (!w || !w->private_clear || m->private_lock || !w->empty_known ||
	    visible_lock256(&m->live) ||
	    w->owners != ALL_BANKS || !w->paused || !w->reversible ||
	    memcmp(&m->live, &w->sample, sizeof(m->live))) {
		m->blocked = true;
		return -EACCES;
	}
	m->grant = w->sample;
	m->owned = w->owners;
	m->paused = w->paused;
	m->reversible = w->reversible;
	m->evidence = true;
	return 0;
}
