/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_RAILS401_H
#define MIEL_RAILS401_H
/* Реализация для miel-pwrap: только биты EN линий PRIMARY_ADIE VCN33 и VCN28.
 * Профиль PMIC дважды читается до записи; неопределённая запись блокирует линию. */
#include "rails401-api.h"

struct rail401_state {
	bool on_by_us;
	bool blocked;
	bool ana_changed;
	u16 saved0, saved1, saved2;
};

static struct rail401_state vcn33_state;
static struct rail401_state vcn28_state;

static int vcn33_read_locked(u16 *con0, u16 *con1, u16 *con0_1, u16 *ana)
{
	static const u16 regs[] = {
		MT6358_LDO_VCN33_CON0_0, MT6358_LDO_VCN33_CON0_1,
		MT6358_LDO_VCN33_CON1, 0x1d1e, 0x1d24,
		MT6358_VCN33_ANA_CON0,
	};
	u32 first[ARRAY_SIZE(regs)], v[ARRAY_SIZE(regs)];
	int pass, i, ret;

	for (pass = 0; pass < 2; pass++) {
		if (pass)
			usleep_range(10, 30);
		for (i = 0; i < ARRAY_SIZE(regs); i++) {
			ret = wacs_fetch(regs[i], &v[i]);
			if (ret)
				return ret;
			if (v[i] == 0xffffu)
				return -EIO;
		}
		if ((v[3] & 0xf) != 1 || (v[4] & 0xe) ||
		    (v[5] & ~0x300u) || (v[5] & 0x300u) == 0)
			return -EBUSY;
		if (!pass) {
			memcpy(first, v, sizeof(first));
			continue;
		}
		if (memcmp(first, v, sizeof(first)))
			return -EAGAIN;
	}
	*con0 = (u16)first[0];
	*con0_1 = (u16)first[1];
	*con1 = (u16)first[2];
	*ana = (u16)first[5];
	return 0;
}

static int vcn33_verify_locked(bool on, u16 *con0p, u16 *con1p, u16 *con0_1p)
{
	u16 con0, con1, con0_1, ana, want, expected_ana;
	int ret;

	ret = vcn33_read_locked(&con0, &con1, &con0_1, &ana);
	if (ret)
		return ret;
	want = on ? 1 : 0;
	expected_ana = on ? ((vcn33_state.saved2 & ~0x300u) | 0x100u) :
			    vcn33_state.saved2;
	if ((con0 & 3) != want || (con1 >> 14) != (on ? 3 : 0) ||
	    (con0_1 & 1) || ana != expected_ana)
		return -EUCLEAN;
	if (con0 != (on ? (vcn33_state.saved0 | 1) : vcn33_state.saved0) ||
	    con0_1 != vcn33_state.saved1)
		return -EUCLEAN;
	if (con0p)
		*con0p = con0;
	if (con1p)
		*con1p = con1;
	if (con0_1p)
		*con0_1p = con0_1;
	return 0;
}

static int vcn33_write_reg_locked(u16 reg, u16 value)
{
	u32 idle;
	ktime_t deadline;

	if (wacs_ready())
		return -EBUSY;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((u32)(reg >> 1) << 16) | value, WACS2_CMD);
	if (wacs_wait_fresh(0, &idle, deadline)) {
		wacs_uncertain = true;
		return -EUCLEAN;
	}
	return 0;
}

static int vcn33_write_locked(bool on)
{
	u16 value = on ? (vcn33_state.saved0 | 1) : vcn33_state.saved0;

	return vcn33_write_reg_locked(MT6358_LDO_VCN33_CON0_0, value);
}

int miel_pwrap_vcn33_switch(bool on);
int miel_pwrap_vcn33_switch(bool on)
{
	u16 con0, con1, con0_1, ana;
	int ret;

	guard(mutex)(&wacs_lock);
	if (vcn33_state.blocked)
		return -EUCLEAN;
	if (!on) {
		if (!vcn33_state.on_by_us)
			return -EACCES;
		ret = vcn33_verify_locked(true, &con0, &con1, &con0_1);
		if (ret) {
			vcn33_state.blocked = true;
			return -EUCLEAN;
		}
		ret = vcn33_write_locked(false);
		if (ret) {
			vcn33_state.blocked = true;
			return ret;
		}
		usleep_range(1000, 1200);
		if (vcn33_state.ana_changed) {
			ret = vcn33_write_reg_locked(MT6358_VCN33_ANA_CON0,
						     vcn33_state.saved2);
			if (ret) {
				vcn33_state.blocked = true;
				return ret;
			}
			usleep_range(1000, 1200);
		}
		ret = vcn33_verify_locked(false, &con0, &con1, &con0_1);
		if (ret) {
			vcn33_state.blocked = true;
			return -EUCLEAN;
		}
		vcn33_state.ana_changed = false;
		vcn33_state.on_by_us = false;
		return 0;
	}
	if (vcn33_state.on_by_us)
		return -EALREADY;
	ret = check_pmic_locked();
	if (ret) {
		vcn33_state.blocked = true;
		return ret;
	}
	ret = vcn33_read_locked(&con0, &con1, &con0_1, &ana);
	if (ret) {
		vcn33_state.blocked = true;
		return ret;
	}
	if ((con0 & 3) || (con0_1 & 1) || (con1 >> 14)) {
		vcn33_state.blocked = true;
		return -EBUSY;
	}
	vcn33_state.saved0 = con0;
	vcn33_state.saved1 = con0_1;
	vcn33_state.saved2 = ana;
	vcn33_state.ana_changed = (ana & 0x300u) != 0x100u;
	if (vcn33_state.ana_changed) {
		ret = vcn33_write_reg_locked(MT6358_VCN33_ANA_CON0,
					     (ana & ~0x300u) | 0x100u);
		if (ret) {
			vcn33_state.blocked = true;
			return ret;
		}
		usleep_range(1000, 1200);
	}
	ret = vcn33_write_locked(true);
	if (ret) {
		vcn33_state.blocked = true;
		return ret;
	}
	usleep_range(1000, 1200);
	ret = vcn33_verify_locked(true, &con0, &con1, &con0_1);
	if (ret) {
		vcn33_state.blocked = true;
		if (!vcn33_write_locked(false)) {
			usleep_range(1000, 1200);
			if (vcn33_state.ana_changed) {
				(void)vcn33_write_reg_locked(
					MT6358_VCN33_ANA_CON0,
					vcn33_state.saved2);
				usleep_range(1000, 1200);
			}
			(void)vcn33_verify_locked(false, NULL, NULL, NULL);
		}
		return -EUCLEAN;
	}
	vcn33_state.on_by_us = true;
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_vcn33_switch);

static int vcn28_read_locked(u16 *con0, u16 *con1)
{
	static const u16 regs[] = {
		MT6358_LDO_VCN28_CON0, MT6358_LDO_VCN28_CON1,
		0x1d8a, 0x1d90,
	};
	u32 first[ARRAY_SIZE(regs)], v[ARRAY_SIZE(regs)];
	int pass, i, ret;

	for (pass = 0; pass < 2; pass++) {
		if (pass)
			usleep_range(10, 30);
		for (i = 0; i < ARRAY_SIZE(regs); i++) {
			ret = wacs_fetch(regs[i], &v[i]);
			if (ret)
				return ret;
			if (v[i] == 0xffffu)
				return -EIO;
		}
		if ((v[2] & 0x1f) != 1 || (v[3] & 0x1e))
			return -EBUSY;
		if (!pass) {
			memcpy(first, v, sizeof(first));
			continue;
		}
		if (memcmp(first, v, sizeof(first)))
			return -EAGAIN;
	}
	*con0 = (u16)first[0];
	*con1 = (u16)first[1];
	return 0;
}

static int vcn28_verify_locked(bool on, u16 *con0p, u16 *con1p)
{
	u16 con0, con1, want;
	int ret;

	ret = vcn28_read_locked(&con0, &con1);
	if (ret)
		return ret;
	want = on ? 1 : 0;
	if ((con0 & 3) != want || (con1 >> 14) != (on ? 3 : 0))
		return -EUCLEAN;
	if (con0 != (on ? (vcn28_state.saved0 | 1) : vcn28_state.saved0))
		return -EUCLEAN;
	if (con0p)
		*con0p = con0;
	if (con1p)
		*con1p = con1;
	return 0;
}

static int vcn28_write_locked(bool on)
{
	u16 value = on ? (vcn28_state.saved0 | 1) : vcn28_state.saved0;
	u32 idle;
	ktime_t deadline;

	if (wacs_ready())
		return -EBUSY;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((u32)(MT6358_LDO_VCN28_CON0 >> 1) << 16) | value,
		   WACS2_CMD);
	if (wacs_wait_fresh(0, &idle, deadline)) {
		wacs_uncertain = true;
		return -EUCLEAN;
	}
	return 0;
}

int miel_pwrap_vcn28_switch(bool on);
int miel_pwrap_vcn28_switch(bool on)
{
	u16 con0, con1;
	int ret;

	guard(mutex)(&wacs_lock);
	if (vcn28_state.blocked)
		return -EUCLEAN;
	if (!on) {
		if (!vcn28_state.on_by_us)
			return -EACCES;
		ret = vcn28_verify_locked(true, &con0, &con1);
		if (ret) {
			vcn28_state.blocked = true;
			return -EUCLEAN;
		}
		ret = vcn28_write_locked(false);
		if (ret) {
			vcn28_state.blocked = true;
			return ret;
		}
		usleep_range(1000, 1200);
		ret = vcn28_verify_locked(false, &con0, &con1);
		if (ret) {
			vcn28_state.blocked = true;
			return -EUCLEAN;
		}
		vcn28_state.on_by_us = false;
		return 0;
	}
	if (vcn28_state.on_by_us)
		return -EALREADY;
	ret = check_pmic_locked();
	if (ret) {
		vcn28_state.blocked = true;
		return ret;
	}
	ret = vcn28_read_locked(&con0, &con1);
	if (ret) {
		vcn28_state.blocked = true;
		return ret;
	}
	if ((con0 & 3) || (con1 >> 14)) {
		vcn28_state.blocked = true;
		return -EBUSY;
	}
	vcn28_state.saved0 = con0;
	vcn28_state.saved1 = 0;
	ret = vcn28_write_locked(true);
	if (ret) {
		vcn28_state.blocked = true;
		return ret;
	}
	usleep_range(1000, 1200);
	ret = vcn28_verify_locked(true, &con0, &con1);
	if (ret) {
		vcn28_state.blocked = true;
		if (!vcn28_write_locked(false)) {
			usleep_range(1000, 1200);
			(void)vcn28_verify_locked(false, NULL, NULL);
		}
		return -EUCLEAN;
	}
	vcn28_state.on_by_us = true;
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_vcn28_switch);

int miel_pwrap_rails401_profile(struct rails401_profile *out);
int miel_pwrap_rails401_profile(struct rails401_profile *out)
{
	static const u16 regs33[] = {
		MT6358_LDO_VCN33_CON0_0, MT6358_LDO_VCN33_CON0_1,
		MT6358_LDO_VCN33_CON1, 0x1d1e, 0x1d24,
		MT6358_VCN33_ANA_CON0,
	};
	static const u16 regs28[] = {
		MT6358_LDO_VCN28_CON0, MT6358_LDO_VCN28_CON1,
		0x1d8a, 0x1d90,
	};
	u32 v;
	int i, ret;

	if (!out)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = check_pmic_locked();
	if (ret)
		return ret;
	for (i = 0; i < ARRAY_SIZE(out->v33); i++) {
		ret = wacs_fetch(regs33[i], &v);
		if (ret)
			return ret;
		if (v == 0xffffu)
			return -EIO;
		out->v33[i] = (u16)v;
	}
	for (i = 0; i < ARRAY_SIZE(out->v28); i++) {
		ret = wacs_fetch(regs28[i], &v);
		if (ret)
			return ret;
		if (v == 0xffffu)
			return -EIO;
		out->v28[i] = (u16)v;
	}
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_rails401_profile);
#endif
