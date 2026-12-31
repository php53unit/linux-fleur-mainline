/* SPDX-License-Identifier: GPL-2.0-only */
/* Общая последовательность. CCIF4 уже открыт и не принадлежит пробе.
 * Защита при выключенном домене требует отдельного подтверждения владельца. */
struct probe32 {
	bool inherited;
	struct cs_io *io;
	struct sp_pair *sp;
	int (*idle)(struct probe32 *);
	int (*protect)(struct probe32 *, bool);
	int (*domain)(struct probe32 *, bool);
	int (*identify)(struct probe32 *, struct cs_session *);
	bool (*accessible)(struct probe32 *);
};

static int radio32(struct probe32 *p, struct cs_session *s, u16 *id)
{
	struct cs_io *io = p->io;
	int i, ret = 0;

	if (!p->accessible(p) || io->read(io, CS_ON, 0x500) & 1 ||
	    io->read(io, CS_RF, 0) & CS_BUSY)
		return -EUCLEAN;
	for (i = 0; i < ARRAY_SIZE(cs_patches); i++) {
		ret = cs_apply(s, i, true);
		if (ret)
			break;
	}
	if (!ret) {
		s->spi_open = true;
		ret = cs_pair(s, id);
	}
	/* При пропуске BUSY нельзя считать содержимое RDAT новым. */
	if (!p->accessible(p) || ret == -EUCLEAN || ret == -ENODATA ||
	    cs_restore_patches(s) || !p->accessible(p))
		return -EUCLEAN;
	return ret;
}

static int run32(struct probe32 *p, u16 *id)
{
	static const enum cs_gate gates[] = { CS_18, CS_PINS, CS_RST };
	struct cs_io *io = p->io;
	struct sp_pair *sp = p->sp;
	struct cs_session s = { .io = io, .drive = U32_MAX, .gates = BIT(CS_CCIF) };
	u16 candidate = 0;
	int i, ret;

	/* Наследуем сброс без права снять его при откате. Старый путь
	 * переключения нужен только для регрессии виртуальной платы. */
	int count = ARRAY_SIZE(gates) - p->inherited;

	if (p->inherited)
		s.gates |= BIT(CS_RST);
	*id = 0;
	if (sp->blocked || io->locked)
		return -EUCLEAN;
	if (io->profile != CS_SHARED)
		return -EOPNOTSUPP;
	for (i = 0; i < 2; i++) {
		ret = cs_permit(io);
		if (!ret)
			ret = p->idle(p);
		if (ret)
			return ret;
	}
	if (cs_permit(io))
		return -EACCES;
	if (p->protect(p, true))
		goto block;
	for (i = 0; i < count; i++) {
		if (sp_settled(sp) || cs_check(&s))
			goto block;
		ret = io->gate(io, gates[i], true);
		if (ret == -EUCLEAN)
			goto block;
		if (ret)
			goto undo;
		s.gates |= BIT(gates[i]);
		if (gates[i] == CS_PINS)
			io->wait(io, 150);
	}
	if (cs_check(&s) || p->domain(p, true) || sp_settled(sp))
		goto block;
	s.gates |= BIT(CS_DOMAIN);
	io->wait(io, 5010);
	ret = p->identify(p, &s);
	if (!ret)
		ret = radio32(p, &s, &candidate);
	if (ret == -EUCLEAN || cs_check(&s) || sp_settled(sp) ||
	    p->domain(p, false) || sp_settled(sp))
		goto block;
	s.gates &= ~BIT(CS_DOMAIN);
	io->wait(io, 100);
undo:
	while (i > 0) {
		enum cs_gate gate = gates[--i];

		if (gate == CS_18)
			io->wait(io, 300);
		if (sp_settled(sp) || cs_check(&s) || io->gate(io, gate, false))
			goto block;
		s.gates &= ~BIT(gate);
	}
	if (cs_check(&s) || sp_settled(sp) || p->protect(p, false) ||
	    cs_permit(io) || p->idle(p))
		goto block;
	if (!ret)
		*id = candidate;
	return ret;
block:
	sp->blocked = io->locked = true;
	return -EUCLEAN;
}
