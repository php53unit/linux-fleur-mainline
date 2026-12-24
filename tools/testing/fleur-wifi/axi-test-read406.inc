// SPDX-License-Identifier: GPL-2.0-only
/* Экспорт только в тестовой сборке Gen4m для окна RAM QEMU. */
int miel_gen4m_test_read_axi406(struct axi_snapshot406 *out);

int miel_gen4m_test_read_axi406(struct axi_snapshot406 *out)
{
	if (!out)
		return -EINVAL;
	guard(mutex)(&miel_live406_lock);
	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    !miel_live406_ready || g_u8CsrOffset != 0x240100000ULL)
		return -ENODEV;
	axi_snapshot406_read(out, live_read_axi406, NULL);
	return out->valid ? 0 : -EIO;
}
EXPORT_SYMBOL_GPL(miel_gen4m_test_read_axi406);

static int stop_live_axi406(const struct miel_gen4m_live406 *owner);
int miel_gen4m_test_stop_axi406(struct axi_capture406 *out);

static int fixture_quiet406(void *ctx)
{
	return 0;
}

static int fixture_stopped406(void *ctx)
{
	u32 cfg;
	int ret = live_dma_read406(NULL, MIEL_WFDMA_CFG406, &cfg);

	if (ret)
		return ret;
	return cfg == BIT(20) ? 0 : -EIO;
}

int miel_gen4m_test_stop_axi406(struct axi_capture406 *out)
{
	const struct miel_gen4m_live406 owner = {
		.check = fixture_quiet406, .quiesce = fixture_quiet406,
		.stopped = fixture_stopped406, .axi_debug = out,
	};
	u32 cfg;
	int ret;

	if (!out)
		return -EINVAL;
	guard(mutex)(&miel_live406_lock);
	if (!of_machine_is_compatible("linux,dummy-virt") ||
	    of_machine_is_compatible("mediatek,mt6781") ||
	    !miel_live406_ready || g_u8CsrOffset != 0x240100000ULL)
		return -ENODEV;
	ret = live_dma_read406(NULL, MIEL_WFDMA_CFG406, &cfg);
	if (ret || cfg != (BIT(20) | MIEL_WFDMA_EN406))
		return ret ?: -EINVAL;
	return stop_live_axi406(&owner);
}
EXPORT_SYMBOL_GPL(miel_gen4m_test_stop_axi406);
