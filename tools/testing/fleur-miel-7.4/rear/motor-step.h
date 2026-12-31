/* SPDX-License-Identifier: GPL-2.0-only */
/* Во время съёмки разрешён один шаг на кадр. Несовпадение показаний
 * не приводит к повтору записи. Время ожидания проверяем по часам. */
struct motor_step {
	unsigned int pending;
	unsigned long long sent_us;
};
static int motor_frame(struct motor_step *m, unsigned int *pos, unsigned int target,
		       unsigned long long now, int (*read_pos)(void),
		       int (*send_pos)(unsigned int))
{
	int delta, observed, rc;
	unsigned int next;

	if (*pos < 336 || *pos > 836 || target < 336 || target > 836)
		return -ERANGE;
	if (m->pending) {
		if (now - m->sent_us < 13000)
			return 0;
		observed = read_pos();
		if (observed < 0)
			return observed;
		if (observed != (int)m->pending)
			return now - m->sent_us >= 60000 ? -EIO : 0;
		*pos = m->pending;
		m->pending = 0;
	}
	if (target == *pos)
		return 0;
	delta = (int)target - (int)*pos;
	next = (int)*pos + (delta > 50 ? 50 : delta < -50 ? -50 : delta);
	rc = send_pos(next);
	if (rc)
		return rc;
	m->sent_us = now;
	m->pending = next;
	return 0;
}
