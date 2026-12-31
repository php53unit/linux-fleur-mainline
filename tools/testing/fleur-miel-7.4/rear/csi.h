/* SPDX-License-Identifier: GPL-2.0-only */
/* Регистры MT6781 для CSI0 C-PHY и CSI1 D-PHY. На этом SoC банки парные.
 * Сохраняем только затронутые поля конфигурации. Не пишем в статусные регистры. */
static void field(struct probe_state *s, void __iomem *addr, u32 mask, u32 bits)
{
	u32 old = readl(addr);

	if (s->nr >= ARRAY_SIZE(s->back)) {
		s->overflow = true;
		return;
	}
	s->back[s->nr++] = (struct saved_field){addr, mask, old & mask};
	writel((old & ~mask) | (bits & mask), addr);
}

static void restore_phy(struct probe_state *s)
{
	while (s->nr) {
		const struct saved_field *v = &s->back[--s->nr];

		writel((readl(v->addr) & ~v->mask) | v->old, v->addr);
		readl(v->addr);
	}
}

static void bank_init(struct probe_state *s, void __iomem *p)
{
	int i;

	field(s, p + 4, 0xf7777, 0x84444);
	for (i = 0x18; i <= 0x20; i += 4)
		field(s, p + i, 0x0ff40ff4, 0x03540354);
	field(s, p + 8, 0x1f1f1f1f, 0x10101010);
	field(s, p + 12, 0x1f1f, 0x1010);
	field(s, p + 0x30, 0x1f1f1f1f, 0x01080808);
	field(s, p + 0x3c, 0x1f1f1f1f, 0x01080808);
	field(s, p + 0x28, 1, 1);
	field(s, p + 0x34, 1, 1);
}

static int bank_power(struct probe_state *s, void __iomem *p)
{
	u32 value;
	int i, ret;

	usleep_range(30, 60);
	field(s, p, 8, 8);
	usleep_range(30, 60);
	field(s, p, 4, 4);
	udelay(2);
	for (i = 0x18; i <= 0x20; i += 4)
		field(s, p + i, 0x10001, 0x10001);
	udelay(2);
	ret = readl_poll_timeout(p + 0x48, value, (value & 0x29) == 0x29, 30, 7000);
	dev_info(s->dev, "Rx bank status=%08x ret=%d\n", value, ret);
	return ret;
}

static int check_input(struct receiver *rx)
{
	struct probe_state *s = state(rx);
	const struct input_port *p = &ports[INPUT];
	void __iomem *a = s->phy + p->lane0, *b = s->phy + p->lane1;
	void __iomem *dp = s->phy + p->lane1 + SZ_4K;
	void __iomem *c = s->sen + SZ_4K * p->id;
	void __iomem *d = c + 0xa00;
	int i, ret;

	ret = ready(board_live);
	if (ret || rx->input != INPUT)
		return ret ?: -EINVAL;
	dev_info(s->dev, "A/B=%08x/%08x D=%08x CSI=%08x ctrl=%08x/%08x\n",
		 readl(a), readl(b), readl(dp), readl(d), readl(c + SEN_CTRL), readl(c + 0x210));
	if (((readl(a) | readl(b)) & 12) || readl(d) & 15 ||
	    (readl(c + SEN_CTRL_EXT) & 1) || (readl(c + TM_CTL) & 1))
		return -EBUSY;
	for (i = 0x18; i <= 0x20; i += 4)
		if ((readl(a + i) | readl(b + i)) & 0x10001)
			return -EBUSY;
	field(s, s->sen + p->top, INPUT == FRONT ? 3 : 0x303, p->select);
	bank_init(s, a);
	bank_init(s, b);
	for (i = 0x20; i <= 0x2c; i += 4)
		field(s, dp + i, INPUT == FRONT ? 0x20ffff00 : 0xffff00,
		      INPUT == FRONT ? 0x20270a00 : 0x270a00);
	if (INPUT == REAR)
		field(s, s->phy + 0x3018, 0x10, 0x10);
	if (INPUT == FRONT) {
		field(s, a, 0x1b61, 0x1a40);
		field(s, b, 0x1b61, 0x1240);
	} else {
		field(s, a, 1, 1);
		field(s, b, 1, 1);
	}
	ret = bank_power(s, a);
	if (!ret)
		ret = bank_power(s, b);
	if (ret)
		return ret;
	if (INPUT == FRONT) {
		field(s, dp + 4, 0x777707, 0x403102);
		field(s, dp, 0xf00, 0xf00);
		field(s, dp, 3, 1);
		field(s, dp + 4, BIT(31), BIT(31));
	} else {
		field(s, s->phy + 0x3000, 15, 7);
	}
	field(s, d + 0xe0, BIT(17), BIT(17));
	field(s, d + 0x10, BIT(8), BIT(8));
	field(s, d + 4, 1, INPUT == REAR);
	field(s, d, U32_MAX, INPUT == REAR ? 7 : 15);
	field(s, d + 8, 0x7ff, INPUT == REAR ? 0x402 : 0);
	field(s, c + 0x210, 1, 1);
	field(s, c + SEN_CTRL, 1, 1);
	/* CAMMUX7, на основной камере не пропускаем соседний поток PDAF. */
	field(s, s->sen + 0x43c, 0x3f1f03, 0x2b0003);
	dev_info(s->dev, "enabled CSI=%08x/%08x/%08x SEN=%08x/%08x VC=%08x\n",
		 readl(d), readl(d + 4), readl(d + 8), readl(c + SEN_CTRL),
		 readl(c + 0x210), readl(s->sen + 0x43c));
	return s->overflow ? -EOVERFLOW : 0;
}

static void report_input(struct probe_state *s)
{
	void __iomem *d = s->sen + SZ_4K * ports[INPUT].id + 0xa00;

	dev_info(s->dev, "CSI+10..2c %08x %08x %08x %08x %08x %08x %08x %08x\n",
		 readl(d + 16), readl(d + 20), readl(d + 24), readl(d + 28),
		 readl(d + 32), readl(d + 36), readl(d + 40), readl(d + 44));
	dev_info(s->dev, "MUX %08x %08x %08x %08x %08x %08x\n",
		 readl(s->sen + 0xd00), readl(s->sen + 0xd04), readl(s->sen + 0xd08),
		 readl(s->sen + 0xd10), readl(s->sen + 0xd14), readl(s->sen + 0xd30));
}
