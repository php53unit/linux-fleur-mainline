/* SPDX-License-Identifier: GPL-2.0-only */
/* Только поля SSHUB MT6366. Не меняем ELR0/CON2/CON5 модема. */
static const u16 hub_regs[] = {
	MT6358_LDO_VSRAM_OTHERS_SSHUB_CON1, MT6358_BUCK_VCORE_SSHUB_CON1,
	MT6358_LDO_VSRAM_OTHERS_SSHUB_CON0, MT6358_BUCK_VCORE_SSHUB_CON0,
	0x134, /* TOP_CLK_CON0.SRCVOLTEN_LP_EN */
};
static const u16 hub_masks[] = { 0x7f7f, 0x7f7f, 3, 3, BIT(4) };
static u16 hub_saved[ARRAY_SIZE(hub_regs)], hub_set[ARRAY_SIZE(hub_regs)];
static int hub_done;
static bool hub_fault;

static int hub_write(int i, u16 from, u16 to)
{
	ktime_t deadline;
	u32 idle;
	u16 old;
	int ret;

	ret = md1_rail411_read(hub_regs[i], &old);
	if (ret || (old & hub_masks[i]) != from)
		return ret ?: -ESTALE;
	if (from == to)
		return 0;
	ret = wacs_ready();
	if (ret)
		return ret;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((u32)(hub_regs[i] >> 1) << 16) |
		   (old & ~hub_masks[i]) | to, WACS2_CMD);
	if (wacs_wait_fresh(0, &idle, deadline)) {
		wacs_uncertain = true;
		hub_fault = true;
		return -EUCLEAN;
	}
	usleep_range(220, 300);
	if (md1_rail411_read(hub_regs[i], &old) || (old & hub_masks[i]) != to) {
		hub_fault = true;
		return -EUCLEAN;
	}
	return 0;
}

/* Вызывается до снятия сброса и при отказе до старта. При неоднозначной
 * записи не посылаем новых команд, включая слепой откат. */
int miel_scp_power449(bool enable, bool others);
int miel_scp_power449(bool enable, bool others)
{
	int ret, i;
	u16 v;

	guard(mutex)(&wacs_lock);
	if (hub_fault)
		return -EUCLEAN;
	ret = check_pmic_locked();
	if (ret)
		return ret;
	if (!enable)
		goto rollback;
	if (hub_done)
		return -EBUSY;
	/* 500000 + n * 6250 мкВ. Рабочее и спящее значения совпадают. */
	hub_set[0] = 0x3838;
	hub_set[1] = 0x1010;
	hub_set[2] = others;
	hub_set[3] = 1;
	hub_set[4] = BIT(4);
	for (i = 0; i < ARRAY_SIZE(hub_regs); i++) {
		ret = md1_rail411_read(hub_regs[i], &v);
		if (ret)
			return ret;
		hub_saved[i] = v & hub_masks[i];
	}
	for (i = 0; i < 2; i++)
		if ((hub_saved[i + 2] & 1) &&
		    (hub_saved[i] != hub_set[i] || hub_saved[i + 2] != hub_set[i + 2]))
			return -EBUSY;
	for (i = 0; i < ARRAY_SIZE(hub_regs); i++) {
		ret = hub_write(i, hub_saved[i], hub_set[i]);
		if (ret)
			goto rollback;
		hub_done++;
	}
	return 0;
rollback:
	while (hub_done && !hub_fault) {
		i = hub_done - 1;
		if (hub_write(i, hub_set[i], hub_saved[i])) {
			hub_fault = true;
			break;
		}
		hub_done--;
	}
	return hub_fault ? -EUCLEAN : ret;
}
EXPORT_SYMBOL_GPL(miel_scp_power449);
