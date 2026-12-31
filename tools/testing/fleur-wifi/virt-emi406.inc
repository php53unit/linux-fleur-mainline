// SPDX-License-Identifier: GPL-2.0-only
/* Вариант сборки только для QEMU. Никаких SMC и аппаратных адресов. */
static struct miel_packet virtual_regions406[2][2];
static unsigned int virtual_step406;
static DEFINE_MUTEX(virtual_lock406);
static unsigned int replay_group406;

static int virtual_readback406(struct miel_transport *bus,
			       const struct miel_packet *tx, struct miel_packet *reply)
{
	unsigned int group = 1 - replay_group406;

	if (replay_group406 >= 2 || tx->start >> 24 != 18)
		return -EPERM;
	*reply = virtual_regions406[1][group];
	if (memcmp(reply, tx, sizeof(*tx)))
		return -ESTALE;
	if (++replay_group406 == 2)
		pr_info("V406_AXI_EMI18 verified=2 writes=0\n");
	return 0;
}

static int virtual_exchange406(struct miel_transport *bus, const struct miel_packet *tx,
			       struct miel_packet *reply)
{
	unsigned int region = virtual_step406 / 2;
	unsigned int group = 1 - virtual_step406 % 2;
	u32 id = region ? 18 : 27;
	u32 rights = group ? 0xb6db6d : 0xb6da28;
	struct miel_packet *word;

	if (region >= ARRAY_SIZE(virtual_regions406))
		return -EPERM;
	if (virtual_step406 == 3)
		rights |= BIT(31);
	if ((tx->start >> 24) != id || (tx->end >> 24) != group || tx->apc != rights)
		return -EINVAL;
	word = &virtual_regions406[region][group];
	*word = *tx;
	*reply = *word;
	virtual_step406++;
	if (virtual_step406 == 4)
		pr_info("V406_VIRT_EMI groups=4 model_lock18=1\n");
	return 0;
}

static struct miel_transport virtual_transport406 = { .exchange = virtual_exchange406 };

static int virtual_submit_bound406(void *arg)
{
	return submit406(&bounds, arg);
}

static int virtual_submit406(const struct emimpu_region_t *region)
{
	struct miel_transport reader = { .exchange = virtual_readback406 };

	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	guard(mutex)(&virtual_lock406);
	if (virtual_transport406.locked && virtual_step406 == 4 && !replay_group406)
		return miel_emi_run406(&reader, virtual_submit_bound406, (void *)region);
	return miel_emi_run406(&virtual_transport406, virtual_submit_bound406, (void *)region);
}
