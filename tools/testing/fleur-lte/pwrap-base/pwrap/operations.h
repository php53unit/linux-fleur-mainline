/* SPDX-License-Identifier: GPL-2.0 */
/* На стенде подменяются только wrap_read и wrap_write. Очередь, ограничения
 * команд и обработка ошибок общие для настоящего модуля и испытаний. */
#include <linux/iopoll.h>
#include <linux/delay.h>
#include <linux/mutex.h>
#include <linux/mfd/mt6358/registers.h>
#include "miel-pwrap.h"

#define WACS2_CMD  0xc20
#define WACS2_DATA 0xc24
#define WACS2_ACK  0xc28
#define AUXADC_RQST0 0x1108
#define AUXADC_ADC0  0x1088
#define FG_CON0 0x0d08
#define FG_CON1 0x0d0a
#define FG_OUT  0x0d8a

/* Снимок счётчика, замер АЦП и переключение двух линий карты неделимы. */
static DEFINE_MUTEX(wacs_lock);

static int wait_state(u32 state, u32 *data)
{
	return read_poll_timeout(wrap_read, *data, ((*data >> 16) & 7) == state,
				 5, 5000, false, WACS2_DATA);
}

static int pmic_read(u16 reg, u16 *value)
{
	u32 data, idle;
	int ret;

	lockdep_assert_held(&wacs_lock);
	if (reg & 1)
		return -EINVAL;
	/* Не подтверждаем чужой или опоздавший ответ. */
	ret = wait_state(0, &idle);
	if (ret)
		return ret;
	wrap_write((u32)(reg >> 1) << 16, WACS2_CMD);
	ret = wait_state(6, &data);
	if (ret)
		return ret;
	wrap_write(1, WACS2_ACK);
	ret = wait_state(0, &idle);
	if (!ret)
		*value = data & 0xffff;
	return ret;
}

static int pmic_write(u16 reg, u16 value)
{
	u32 idle;
	int ret;

	lockdep_assert_held(&wacs_lock);
	/* Только команды ранее проверенных потребителей. Записи в VCN и VS2
	 * здесь нет даже для кода диагностики WMT. */
	switch (reg) {
	case MT6358_LDO_VMCH_CON0:
	case MT6358_LDO_VMC_CON0:
		if (value > 1)
			return -EINVAL;
		break;
	case AUXADC_RQST0:
		if (value != BIT(0) && value != BIT(3) && value != BIT(4))
			return -EINVAL;
		break;
	case FG_CON1:
		if (value && value != BIT(0) && value != BIT(3))
			return -EINVAL;
		break;
	default:
		return -EPERM;
	}
	ret = wait_state(0, &idle);
	if (ret)
		return ret;
	wrap_write(BIT(31) | ((u32)(reg >> 1) << 16) | value, WACS2_CMD);
	return wait_state(0, &idle);
}

static int check_pmic_locked(void)
{
	u16 test, id;
	int ret;

	lockdep_assert_held(&wacs_lock);
	if (wrap_read(0x9c) != 1 || wrap_read(0xa0) != 1 ||
	    !(wrap_read(WACS2_DATA) & BIT(22)))
		return -ENODEV;
	ret = pmic_read(0x040e, &test);
	if (!ret)
		ret = pmic_read(MT6358_SWCID, &id);
	if (ret)
		return ret;
	return test == 0x5aa5 && id == 0x6610 ? 0 : -ENODEV;
}

static int check_pmic(void)
{
	guard(mutex)(&wacs_lock);
	return check_pmic_locked();
}

static int read_many(const u16 *regs, u16 *values, size_t count)
{
	size_t i;
	int ret;

	for (i = 0; i < count; i++) {
		ret = pmic_read(regs[i], &values[i]);
		if (ret)
			return ret;
	}
	return 0;
}

int miel_pwrap_calibration(struct miel_calibration *cal)
{
	static const u16 regs[] = { 0x0fa8, 0x11ce, 0x11d0, 0x11d2 };
	u16 v[ARRAY_SIZE(regs)];
	int ret;

	if (!cal)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = check_pmic_locked();
	if (!ret)
		ret = read_many(regs, v, ARRAY_SIZE(regs));
	if (!ret)
		*cal = (struct miel_calibration){ v[0], v[1], v[2], v[3] };
	return ret;
}

static int radio_locked(struct miel_radio *out)
{
	/* MT6781 upmu_hw.h. Два бита разрешения VCN33 относятся к разным
	 * потребителям общего LDO. VS2 возвращаем в кодах, без изменения. */
	static const u16 regs[] = {
		MT6358_LDO_VCN18_CON0, MT6358_LDO_VCN28_CON0,
		MT6358_LDO_VCN33_CON0_0, MT6358_LDO_VCN33_CON0_1,
		MT6358_BUCK_VS2_ELR0, 0x170a, 0x172a,
	};
	u16 v[ARRAY_SIZE(regs)];
	int ret;

	if (!out)
		return -EINVAL;
	lockdep_assert_held(&wacs_lock);
	ret = read_many(regs, v, ARRAY_SIZE(regs));
	if (!ret)
		*out = (struct miel_radio){
			.vcn18 = v[0] & 1, .vcn28 = v[1] & 1,
			.vcn33_bt = v[2] & 1, .vcn33_wifi = v[3] & 1,
			.vs2 = v[4] & 0x7f, .vs2_sleep = v[5] & 0x7f,
			.vs2_vote = v[6] & 0x7f,
		};
	return ret;
}

int miel_pwrap_radio(struct miel_radio *out)
{
	guard(mutex)(&wacs_lock);
	return radio_locked(out);
}

int miel_pwrap_snapshot(struct miel_supply *out)
{
	/* Считываем DA, а не только запросы RG. VS2_VOTER читаем по
	 * основному адресу, не трогая соседние SET и CLR.
	 */
	static const u16 regs[] = {
		MT6358_LDO_VCN18_CON1, MT6358_LDO_VCN28_CON1, MT6358_LDO_VCN33_CON1,
		MT6358_BUCK_VS2_DBG0, MT6358_BUCK_VS2_DBG1, 0x1724,
	};
	struct miel_supply s = {};
	u16 raw[ARRAY_SIZE(regs)];
	int ret;

	if (!out)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = check_pmic_locked();
	if (!ret)
		ret = radio_locked(&s.request);
	if (!ret)
		ret = read_many(regs, raw, ARRAY_SIZE(regs));
	if (ret)
		return ret;
	s.status18 = raw[0] >> 14;
	s.status28 = raw[1] >> 14;
	s.status33 = raw[2] >> 14;
	s.vs2_code = raw[3] & 0x7f;
	s.vs2_enable = raw[4] & 1;
	s.vs2_voters = raw[5] & 0xfff;
	*out = s;
	return 0;
}

int miel_pwrap_rail(unsigned int id, u16 *code)
{
	static const struct { u16 reg, status; } rails[] = {
		{ MT6358_BUCK_VPROC11_DBG0, MT6358_BUCK_VPROC11_DBG1 },
		{ MT6358_LDO_VSRAM_PROC11_DBG0, MT6358_LDO_VSRAM_PROC11_DBG1 },
		{ MT6358_BUCK_VPROC12_DBG0, MT6358_BUCK_VPROC12_DBG1 },
		{ MT6358_LDO_VSRAM_PROC12_DBG0, MT6358_LDO_VSRAM_PROC12_DBG1 },
	};
	u16 status;
	int ret;

	if (id >= ARRAY_SIZE(rails) || !code)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = pmic_read(rails[id].status, &status);
	if (ret || (status & 3) != 3)
		return ret ?: -ENODATA;
	return pmic_read(rails[id].reg, code);
}

int miel_pwrap_sample(unsigned int ch, u16 *raw)
{
	int ret, i;
	u16 val;

	if (!raw || (ch != 0 && ch != 3 && ch != 4))
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	/* Запрос BAT_TEMP через CH3 без переключения TDET. */
	ret = pmic_read(AUXADC_RQST0, &val);
	if (ret || val)
		return ret ?: -EBUSY;
	ret = pmic_write(AUXADC_RQST0, BIT(ch));
	if (ret)
		return ret;
	usleep_range(1600, 2100);
	for (i = 0; i < 40; i++) {
		ret = pmic_read(AUXADC_ADC0 + 2 * ch, &val);
		if (ret)
			return ret;
		if (val & BIT(15)) {
			*raw = val & GENMASK(14, 0);
			return 0;
		}
		usleep_range(150, 250);
	}
	return -ETIMEDOUT;
}

static int latch_ready(bool ready)
{
	int ret, n;
	u16 val;

	for (n = 0; n < 30; n++) {
		ret = pmic_read(FG_CON1, &val);
		if (ret)
			return ret;
		if (!!(val & BIT(15)) == ready)
			return 0;
		usleep_range(100, 200);
	}
	return -ETIMEDOUT;
}

int miel_pwrap_gauge(bool car, u16 *low, u16 *high)
{
	u16 val, raw, hi = 0;
	int ret, clear, idle;

	if (!low || !high)
		return -EINVAL;
	guard(mutex)(&wacs_lock);
	ret = pmic_read(FG_CON0, &val);
	if (ret || !(val & BIT(0)))
		return ret ?: -ENODATA;
	ret = pmic_read(FG_CON1, &val);
	if (ret || val)
		return ret ?: -ENODATA;
	ret = pmic_write(FG_CON1, BIT(0));
	if (!ret)
		ret = latch_ready(true);
	if (!ret)
		ret = pmic_read(car ? 0xd14 : FG_OUT, &raw);
	if (!ret && car)
		ret = pmic_read(0xd16, &hi);
	// Завершаем свой запрос и при тайм-ауте. Старое значение не публикуем.
	clear = pmic_write(FG_CON1, BIT(3));
	if (!clear)
		clear = latch_ready(false);
	idle = pmic_write(FG_CON1, 0);
	if (ret || clear || idle)
		return ret ?: clear ?: idle;
	ret = pmic_read(FG_CON1, &val);
	if (ret || val)
		return ret ?: -EIO;
	*low = raw;
	*high = hi;
	return 0;
}

static int read_rails(u16 *state)
{
	static const u16 regs[] = {
		0x040e, MT6358_SWCID, MT6358_LDO_VMCH_CON0, MT6358_VMCH_ANA_CON0,
		MT6358_LDO_VMC_CON0, MT6358_VMC_ANA_CON0,
		MT6358_LDO_VMCH_CON1, MT6358_LDO_VMC_CON1,
	};
	int i, ret;

	if (wrap_read(0x9c) != 1 || wrap_read(0xa0) != 1 ||
	    !(wrap_read(WACS2_DATA) & BIT(22)))
		return -ENODEV;
	for (i = 0; i < ARRAY_SIZE(regs); i++) {
		ret = pmic_read(regs[i], &state[i]);
		if (ret)
			return ret;
		if (!i && state[0] != 0x5aa5)
			return -EIO;
	}
	pr_info("miel-sd: id=%04x VMCH=%04x/%04x VMC=%04x/%04x status=%04x/%04x\n",
		state[1], state[2], state[3], state[4], state[5], state[6], state[7]);
	return 0;
}


// MT6366. Разрешены только два бита EN. Селекторы напряжений и калибровку не пишем.
static int rail_switch(u16 reg, bool on)
{
	u16 value;
	int ret;

	if (reg != MT6358_LDO_VMCH_CON0 && reg != MT6358_LDO_VMC_CON0)
		return -EINVAL;
	ret = pmic_read(reg, &value);
	if (ret || value > 1)
		return ret ?: -EINVAL;
	if (on == value)
		return 0;
	ret = pmic_write(reg, on);
	if (ret)
		return ret;
	usleep_range(3000, 4000);
	ret = pmic_read(reg, &value);
	return ret ?: (value != on ? -EIO : 0);
}

int miel_pwrap_sd(void)
{
	u16 s[8];
	int ret;

	guard(mutex)(&wacs_lock);
	ret = read_rails(s);

	if (ret)
		return ret;
	if (s[1] != 0x6610 || s[3] != 0x0300 || s[5] != 0x0b00)
		return -ENODEV;
	if (s[2] == 1 && s[4] == 1 && (s[6] & s[7] & BIT(15)))
		return 0;
	if (s[2] || s[4] || s[6] || s[7])
		return -EBUSY;

	ret = rail_switch(MT6358_LDO_VMCH_CON0, true);
	if (!ret)
		ret = rail_switch(MT6358_LDO_VMC_CON0, true);
	if (!ret)
		ret = read_rails(s);
	if (!ret && s[2] == 1 && s[4] == 1 && (s[6] & s[7] & BIT(15)))
		return 0;
	/* В откат попадаем только после подтверждения двух выключенных линий. */
	if (rail_switch(MT6358_LDO_VMC_CON0, false))
		pr_err("miel-sd: VMC rollback failed\n");
	if (rail_switch(MT6358_LDO_VMCH_CON0, false))
		pr_err("miel-sd: VMCH rollback failed\n");
	return ret ?: -EIO;
}
