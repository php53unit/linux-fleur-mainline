// SPDX-License-Identifier: GPL-2.0-only
/* Между двумя сеансами сохраняем один PMIC и один SCPSYS. Сбрасываем
 * только индекс ожидаемого пакета в стенде v332 после подтверждения OFF. */
struct board338 {
	struct sim333 sp;
	u32 ram[4];
	u64 boots;
	bool new_event;
};

static int count338(struct boot334 *b, u64 *count)
{
	struct board338 *board = container_of(sim333_of(b->conn.sp), struct board338, sp);

	*count = board->boots + (board->new_event && sim334_of(b)->releases);
	return 0;
}

static int session338(struct session318 *s, struct board338 *board, enum fault77 fault)
{
	struct adapter318 a = { .owner = lease318, .session = {
		.mem = s->mem, .expected = s->expected, .validate = s->validate, .step = 4 } };
	struct resource window = DEFINE_RES_MEM(0x10000000, SZ_4K);
	struct resource mcu = DEFINE_RES_MEM(0x18002000, SZ_4K);
	struct sim334 v = {};
	struct boot334 *b = &v.boot;
	struct start331 *path = &b->conn.power.path;
	struct sim333 *sp = &board->sp;
	int rc;

	mutex_init(&a.session.guard);
	b->conn.sp = &sp->pair;
	b->conn.power.port = (struct port58) {
		.box = { m.box[0], NULL, m.box[2] },
		.set = { &m.set[0], &m.set[1] }, .clr = &m.clr,
		.owns = owns332, .drained = drained332,
	};
	*path = (struct start331) { .axi = &window, .irq = 1,
		.dma_mask = U32_MAX, .proof = allow332 };
	b->rst = (struct reset_control *)sp;
	b->base = (void __iomem *)sp;
	b->window = &mcu;
	b->resources = allow332;
	b->boot_count = count338;
	b->live = live334;
	b->quiescent = quiet334;
	m.fault = fault;
	rc = run334(&a.session, b);
	if (rc != (board->new_event ? 0 : -ETIMEDOUT) ||
	    v.samples != (board->new_event ? 2 : 0))
		return -EINVAL;
	if (!rc) {
		if (!sp->reset || m.sent != 5 || m.reg[0x1c66 / 2] != 0xc200)
			return -EINVAL;
		board->boots++;
		mutex_lock(&a.session.guard);
		rc = stop331(path);
		mutex_unlock(&a.session.guard);
	}
	if (m.bad || sp->bad || sp->reset || v.stops != 1 || v.releases != 1 ||
	    m.reads != m.acks || m.sent != 8 || sp->gate != SP_CCIF ||
	    sp->prot != SP_ALL || sp->ctl != (BIT(20) | SP_OFF) ||
	    run334(&a.session, b) != -EACCES)
		return -EINVAL;
	if (fault != OK)
		return rc == -EUCLEAN && path->stop_error == -EUCLEAN &&
		       b->conn.power.blocked ? -EUCLEAN : -EINVAL;
	if (path->stop_error || m.reg[0x1c66 / 2] != 0x200 ||
	    m.reg[0x1c58 / 2] || m.reg[0x1c5a / 2] != 1 || m.reg[0x1c60 / 2])
		return -EINVAL;
	return rc;
}

static int check338(struct session318 *s)
{
	static const u32 marker[] = { 0xaced, 0x1234, 0xabcd, 0x7654 };
	unsigned int i;

	for (i = 0; i < 8; i++) {
		struct board338 board = {
			.sp = { .ctl = SP_OFF | BIT(20), .gate = SP_CCIF, .prot = SP_ALL,
				.pair = { .allowed = allowed333, .accepted = accepted333,
					.read = read333, .write = write333, .delay = delay333,
					.ctl = SP_OFF, .prot = SP_ALL, .gated = true } },
			.new_event = true,
		};
		enum fault77 fault = i == 6 ? STUCK_EN : i == 7 ? STUCK_STB : OK;
		int rc;

		mutex_init(&board.sp.pair.lock);
		memset(&m, 0, sizeof(m));
		m.reg[0x1c5a / 2] = 1;
		m.reg[0x1c66 / 2] = 0x200;
		m.reg[0x1e8c / 2] = 0xc00;
		memcpy(board.ram, marker, sizeof(marker));
		rc = session338(s, &board, fault);
		if (fault != OK) {
			if (rc != -EUCLEAN || board.sp.writes != 20 ||
			    m.reg[0x1c66 / 2] != (0x200 | (i == 6 ? BIT(15) : BIT(14))))
				return -EINVAL;
			continue;
		}
		if (rc || board.boots != 1 || board.sp.writes != 20)
			return -EINVAL;
		/* Никакой физической записи в SRAM. Варьируем сохранность
		 * контрольных слов независимо от нового события MCU. */
		memset(board.ram, 0, (i / 2) * sizeof(marker) / 2);
		board.new_event = i & 1;
		m.sent = 0;
		rc = session338(s, &board, OK);
		if (rc != (board.new_event ? 0 : -ETIMEDOUT) ||
		    board.boots != 1 + board.new_event || board.sp.writes != 40 ||
		    board.ram[0] != (i < 2 ? marker[0] : 0) ||
		    board.ram[3] != (i < 4 ? marker[3] : 0))
			return -EINVAL;
	}
	pr_info("MIEL19 V338 cases=8 retention=3 fresh=3 stale=3 off_blocked=2\n");
	return 0;
}
