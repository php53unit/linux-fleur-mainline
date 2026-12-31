/* SPDX-License-Identifier: GPL-2.0-only */
static int entry246(struct replay246 *c)
{
	u32 state;
	int rc, i;

	if (c->sent71)
		return -EALREADY;
	/* Снимаем только старый платформенный ACK с зафиксированным в v70 словом. */
	c->free71 = c->ask71 = c->edge71 = c->idle71 = false;
	for (i = 0; i < 2; i++) {
		rc = sample246(c, &state);
		if (rc || state != 2 || c->reply[c->reads++] != 1)
			return rc ?: -EBUSY;
	}
	rc = sample246(c, &state);
	if (rc || state != 2)
		return rc ?: -ESTALE;
	return 0;
}
