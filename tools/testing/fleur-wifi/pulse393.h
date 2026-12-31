/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_PULSE393_H
#define MIEL_PULSE393_H
/* Реализация для miel-pwrap. Пишем только бит EN VCN18 через WACS2,
 * предварительно дважды проверив профиль PMIC и исходное состояние.
 * После неопределённой записи возвращаем -EUCLEAN и блокируем повторы. */
#include "pulse393-api.h"

static bool vcn393_on_by_us;
static bool vcn393_blocked;
static u16 vcn393_saved;

static int vcn393_read_locked(u16 *con0, u16 *con1)
{
	static const u16 regs[] = {
		MT6358_LDO_VCN18_CON0, MT6358_LDO_VCN18_CON1,
		0x1c5a, 0x1c60, 0x1e8c,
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
		if ((v[2] & 0xf) != 1 || (v[3] & 0xe) || (v[4] & 0xf0f) != 0xc00)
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

static int vcn393_verify_locked(bool on, bool use_saved, u16 *con0p, u16 *con1p)
{
	u16 con0, con1, want;
	int ret;

	ret = vcn393_read_locked(&con0, &con1);
	if (ret)
		return ret;
	want = on ? 1 : 0;
	if ((con0 & 3) != want || (con1 >> 14) != (on ? 3 : 0))
		return -EUCLEAN;
	if (use_saved) {
		u16 expected = on ? (vcn393_saved | 1) : vcn393_saved;

		if (con0 != expected)
			return -EUCLEAN;
	}
	if (con0p)
		*con0p = con0;
	if (con1p)
		*con1p = con1;
	return 0;
}

static int vcn393_write_locked(bool on)
{
	u16 value = on ? (vcn393_saved | 1) : vcn393_saved;
	u32 idle;
	ktime_t deadline;

	if (wacs_ready())
		return -EBUSY;
	deadline = ktime_add_us(ktime_get(), 5000);
	wrap_write(BIT(31) | ((u32)(MT6358_LDO_VCN18_CON0 >> 1) << 16) | value,
		   WACS2_CMD);
	if (wacs_wait_fresh(0, &idle, deadline)) {
		wacs_uncertain = true;
		return -EUCLEAN;
	}
	return 0;
}

int miel_pwrap_vcn393_switch(bool on);
int miel_pwrap_vcn393_switch(bool on)
{
	u16 con0, con1;
	int ret;

	guard(mutex)(&wacs_lock);
	if (vcn393_blocked)
		return -EUCLEAN;
	if (!on) {
		if (!vcn393_on_by_us)
			return -EACCES;
		ret = vcn393_verify_locked(true, true, &con0, &con1);
		if (ret) {
			vcn393_blocked = true;
			return -EUCLEAN;
		}
		ret = vcn393_write_locked(false);
		if (ret) {
			vcn393_blocked = true;
			return ret;
		}
		usleep_range(1000, 1200);
		ret = vcn393_verify_locked(false, true, &con0, &con1);
		if (ret) {
			vcn393_blocked = true;
			return -EUCLEAN;
		}
		vcn393_on_by_us = false;
		return 0;
	}
	if (vcn393_on_by_us)
		return -EALREADY;
	ret = check_pmic_locked();
	if (ret) {
		vcn393_blocked = true;
		return ret;
	}
	ret = vcn393_verify_locked(false, false, &con0, &con1);
	if (ret) {
		vcn393_blocked = true;
		return ret;
	}
	vcn393_saved = con0;
	ret = vcn393_write_locked(true);
	if (ret) {
		vcn393_blocked = true;
		return ret;
	}
	usleep_range(1000, 1200);
	ret = vcn393_verify_locked(true, true, &con0, &con1);
	if (ret) {
		/* Запись WACS2 уже подтверждена, но EN/STB не сошлись:
		 * одна попытка вернуть выключенное состояние и блокировка. */
		vcn393_blocked = true;
		if (!vcn393_write_locked(false)) {
			usleep_range(1000, 1200);
			(void)vcn393_verify_locked(false, true, NULL, NULL);
		}
		return -EUCLEAN;
	}
	vcn393_on_by_us = true;
	return 0;
}
EXPORT_SYMBOL_GPL(miel_pwrap_vcn393_switch);
#endif
