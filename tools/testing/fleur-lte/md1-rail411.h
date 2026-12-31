/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_MD1_RAIL411_H
#define MIEL_MD1_RAIL411_H
#include "md1-rail411-api.h"

int miel_pwrap_md1_rail411_snapshot(struct miel_md1_rail411 *out)
{
	static const u16 regs[] = {
		MT6358_BUCK_VMODEM_ELR0, MT6358_BUCK_VMODEM_DBG0,
		MT6358_LDO_VSRAM_CON2, MT6358_LDO_VSRAM_CON5,
	};
	u32 first[ARRAY_SIZE(regs)], value;
	int pass, i, ret;

	if (!out)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = check_pmic_locked();
	if (ret)
		return ret;
	for (pass = 0; pass < 2; pass++) {
		if (pass)
			usleep_range(10, 30);
		for (i = 0; i < ARRAY_SIZE(regs); i++) {
			ret = wacs_fetch(regs[i], &value);
			if (ret)
				return ret;
			if (value == 0xffffu)
				return -EIO;
			if (!pass)
				first[i] = value;
			else if (first[i] != value)
				return -EAGAIN;
		}
	}
	out->vmodem_set = first[0] & 0x7f;
	out->vmodem_actual = first[1] & 0x7f;
	out->vsram_others = first[2] & 0x7f;
	out->vsram_core = first[3] & 0x7f;
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_md1_rail411_snapshot);
/* Запись ограничена двумя штатными селекторами MT6781. */
static struct {
	bool active, blocked;
	u16 reg[2], before[2], confirmed[2];
} md1_rail411_state;

static int md1_rail411_read(u16 reg, u16 *value)
{
	u32 word;
	int ret = wacs_fetch(reg, &word);

	if (ret)
		return ret;
	if (word == 0xffffu)
		return -EIO;
	*value = word;
	return 0;
}

static int md1_rail411_write(u16 reg, u16 value)
{
	ktime_t deadline;
	u32 idle;
	u16 actual;
	int ret;

	if (reg != MT6358_BUCK_VMODEM_ELR0 &&
	    reg != MT6358_LDO_VSRAM_CON2 && reg != MT6358_LDO_VSRAM_CON5)
		return -EPERM;
	ret = wacs_ready();
	if (ret)
		return ret;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((u32)(reg >> 1) << 16) | value, WACS2_CMD);
	ret = wacs_wait_fresh(0, &idle, deadline);
	if (ret) {
		wacs_uncertain = true;
		return -EUCLEAN;
	}
	ret = md1_rail411_read(reg, &actual);
	return ret ? ret : actual == value ? 0 : -EUCLEAN;
}

int miel_pwrap_md1_rail411_prepare(bool core, u8 expected_vm, u8 target_vm,
				  u8 expected_sram)
{
	u16 vm_actual, value;
	int i, ret;

	if (!target_vm || target_vm > 0x7f || expected_vm > 0x7f ||
	    expected_sram > 0x7f)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	if (md1_rail411_state.blocked || md1_rail411_state.active)
		return -EBUSY;
	ret = check_pmic_locked();
	if (ret)
		return ret;
	/* Порядок производителя: сначала VSRAM, затем VMODEM. */
	md1_rail411_state.reg[0] = core ? MT6358_LDO_VSRAM_CON5 :
					 MT6358_LDO_VSRAM_CON2;
	md1_rail411_state.reg[1] = MT6358_BUCK_VMODEM_ELR0;
	for (i = 0; i < 2; i++) {
		ret = md1_rail411_read(md1_rail411_state.reg[i], &value);
		if (ret)
			return ret;
		md1_rail411_state.before[i] = value;
		md1_rail411_state.confirmed[i] = value;
	}
	ret = md1_rail411_read(MT6358_BUCK_VMODEM_DBG0, &vm_actual);
	if (ret)
		return ret;
	if ((md1_rail411_state.before[0] & 0x7f) != expected_sram ||
	    (md1_rail411_state.before[1] & 0x7f) != expected_vm ||
	    (vm_actual & 0x7f) != expected_vm)
		return -EAGAIN;
	md1_rail411_state.active = true;
	for (i = 0; i < 2; i++) {
		value = (md1_rail411_state.before[i] & ~0x7fu) |
			(i ? target_vm : 0x4f);
		if (value != md1_rail411_state.confirmed[i]) {
			ret = md1_rail411_write(md1_rail411_state.reg[i], value);
			if (ret) {
				/* Неизвестный результат записи запрещает повтор. */
				md1_rail411_state.blocked = true;
				return ret;
			}
			md1_rail411_state.confirmed[i] = value;
		}
	}
	ret = md1_rail411_read(MT6358_BUCK_VMODEM_DBG0, &vm_actual);
	if (ret || (vm_actual & 0x7f) != target_vm) {
		md1_rail411_state.blocked = true;
		return ret ? ret : -EUCLEAN;
	}
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_md1_rail411_prepare);

int miel_pwrap_md1_rail411_restore(void)
{
	u16 value;
	int i, ret;

	guard(mutex)(&wacs_lock);
	if (md1_rail411_state.blocked)
		return -EUCLEAN;
	if (!md1_rail411_state.active)
		return -EINVAL;
	ret = check_pmic_locked();
	if (ret)
		return ret;
	/* Сначала сверяем обе линии, чтобы не затереть чужие изменения. */
	for (i = 0; i < 2; i++) {
		ret = md1_rail411_read(md1_rail411_state.reg[i], &value);
		if (ret || value != md1_rail411_state.confirmed[i]) {
			md1_rail411_state.blocked = true;
			return ret ? ret : -EUCLEAN;
		}
	}
	for (i = 1; i >= 0; i--) {
		if (md1_rail411_state.confirmed[i] == md1_rail411_state.before[i])
			continue;
		ret = md1_rail411_write(md1_rail411_state.reg[i],
					md1_rail411_state.before[i]);
		if (ret) {
			md1_rail411_state.blocked = true;
			return ret;
		}
	}
	md1_rail411_state.active = false;
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_md1_rail411_restore);
#endif
