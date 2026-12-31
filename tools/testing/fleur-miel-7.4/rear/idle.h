/* SPDX-License-Identifier: GPL-2.0-only */
struct idle_state {
	unsigned int en, qi, ana, op, hw, cfg, clk, load, aux, trim;
	unsigned int oc, irq, enabled, masked;
};

static int snapshot(struct lens_io *io, struct idle_state *s)
{
	unsigned int en, qi;
	int rc;

	rc = lens_state(io, &s->en, &s->ana, &s->qi);
	if (rc)
		return rc;
	if (s->en || (s->qi & 0xc000))
		return -EBUSY;
	rc = lens_read(io, VCM_OP, &s->op) ?:
	     lens_read(io, VCM_OP_CFG, &s->hw) ?:
	     lens_read(io, MT6358_LDO_VIBR_CON2, &s->cfg) ?:
	     lens_read(io, MT6358_LDO_VIBR_CON3, &s->load) ?:
	     lens_read(io, VCM_CLK, &s->clk) ?:
	     lens_read(io, VCM_AUX, &s->aux) ?:
	     lens_read(io, VCM_TRIM, &s->trim) ?:
	     lens_read(io, VCM_IRQ_EN, &s->enabled) ?:
	     lens_read(io, VCM_IRQ_MASK, &s->masked) ?:
	     lens_read(io, VCM_OC, &s->oc) ?:
	     lens_read(io, VCM_IRQ, &s->irq) ?:
	     lens_read(io, VCM_EN, &en) ?:
	     lens_read(io, VCM_QI, &qi);
	if (rc)
		return rc;
	if (en != s->en || qi != s->qi)
		return -ESTALE;
	/* Соседние прерывания к VIBR не относятся. */
	s->oc &= 0x1000;
	s->irq &= 0x1000;
	s->enabled &= 0x1000;
	s->masked &= 0x1000;
	return 0;
}
