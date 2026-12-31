/* SPDX-License-Identifier: GPL-2.0-only */
/* Общий путь владельца и virt. Вызывающий удерживает сеанс CONSYS.
 * Отдельный захват WACS2 нужен только на время одного перехода. */
static int transition40(struct rail32 *r, struct regulator_dev *dev, bool on)
{
	struct cs_io *io = r->io;
	unsigned int word, status;
	int i, ret = -EUCLEAN;

	if (!mutex_trylock(&wacs_lock))
		return -EBUSY;
	if (r->failed || !r->profile || !io->wait || wacs_uncertain ||
	    cs_permit(io) || r->profile(io) ||
	    (on ? r->epoch != 0 : (!r->held || r->epoch != io->generation)) ||
	    reg_read32(r, MT6358_LDO_VCN18_CON0, &word) ||
	    (word & 3) != !on || (!on && word != (r->saved | 1)))
		goto fail;
	if (on) {
		r->saved = word;
		r->epoch = io->generation;
	}
	r->turning_on = on;
	if (vcn18_request(dev, on))
		goto fail;
	/* Не выдаём результат по одному мгновенному уровню EN/STB. */
	for (i = 0; i < 2; i++) {
		io->wait(io, on && !i ? 300 : 10);
		if (wacs_uncertain || io->generation != r->epoch || cs_permit(io) ||
		    r->profile(io) || reg_read32(r, MT6358_LDO_VCN18_CON0, &word) ||
		    word != (r->saved | on) ||
		    reg_read32(r, MT6358_LDO_VCN18_CON1, &status) ||
		    (status >> 14) != (on ? 3 : 0))
			goto fail;
	}
	r->held = on;
	ret = 0;
	goto out;
fail:
	/* Запись могла дойти до PMIC. Повтор без сверки опасен. */
	r->failed = true;
out:
	mutex_unlock(&wacs_lock);
	return ret;
}
