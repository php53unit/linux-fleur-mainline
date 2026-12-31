/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_ADC_MATH_H
#define MIEL_ADC_MATH_H
// Для MT6366 на этой плате коэффициенты входных делителей равны 3 и 2.
static int battery_uv(unsigned int adc)
{
	if (!adc || adc >= 32767)
		return -ERANGE;
	return (int)((adc * 5400000ULL + 16384) / 32768);
}

// Таблица NTC 100 кОм из mtk_battery_table.h для MT6781.
// Используется номинальная опора 2,8 В без переключения линии BATON.
static int ntc_deci(unsigned int raw, int *temp)
{
	static const unsigned int ohms[] = {
		4251000, 3005000, 2149000, 1554000, 1135000, 837800, 624100,
		469100, 355600, 271800, 209400, 162500, 127000, 100000, 79230,
		63180, 50680, 40900, 33190, 27090, 22220, 18320, 15180,
	};
	unsigned int i, v, r;

	if (raw >= 4096)
		return -ERANGE;
	v = (raw * 3600 + 2048) / 4096;
	if (!v || v >= 2800)
		return -ERANGE;
	r = 100000U * v / (2800 - v);
	if (r > ohms[0] || r < ohms[ARRAY_SIZE(ohms) - 1])
		return -ERANGE;
	for (i = 1; i < ARRAY_SIZE(ohms); i++) {
		if (r >= ohms[i]) {
			*temp = -400 + 50 * ((int)i - 1) +
				(int)(50 * (ohms[i-1] - r) / (ohms[i-1] - ohms[i]));
			return 0;
		}
	}
	return -ERANGE;
}

// Это температура самого PMIC. Встроенный датчик процессора здесь не используется.
static int chip_milli(unsigned int adc, unsigned int deg, unsigned int vts,
		      unsigned int slope, int *temp)
{
	int mvdiff, div;

	if (!adc || adc >= 4095 || !(deg & 256) || (deg & 63) < 38 ||
	    (deg & 63) > 60 || !(vts & 8191) || (vts & 8191) >= 4095)
		return -ERANGE;
	div = 1681 + ((slope & 256) ? -10 : 10) * (int)(slope & 63);
	mvdiff = ((int)adc - (int)(vts & 8191)) * 1800;
	*temp = (int)(deg & 63) * 500 - (int)(((long long)mvdiff * 1000000) / (4096 * div));
	return *temp < -40000 || *temp > 125000 ? -ERANGE : 0;
}
// MT6366 кодирует отрицательный ток обратным кодом. Как в драйвере Xiaomi,
// сначала округляем вниз до 0,1 мА, затем учитываем шунт 5 вместо 10 мОм.
// Знак для Linux выбран положительным при заряде батареи.
static int gauge_ua(unsigned short raw)
{
	int magnitude = raw > 32767 ? 65535 - raw : raw;
	int ua = (int)(magnitude * 381470LL / 100000) * 200;

	return raw > 32767 ? -ua : ua;
}

static int selector_uv(unsigned int raw, unsigned int shift)
{
	return 500000 + ((raw >> shift) & 0x7f) * 6250;
}
// FG_CAR хранит накопленное изменение, со своим нулём и знаком.
// Округление как в mt6366_gauge.c, включая шунт 5 мОм.
static int car_uah(unsigned short lo, unsigned short hi)
{
	int n = (lo >> 11) | ((hi & 32767) << 5);
	int neg = hi & 32768;

	if (!n || n == 0xfffff)
		return 0;
	if (neg)
		n = 0xfffff - n;
	n = (int)((n * 108507LL / 10000 + 5) / 10) * 200;
	return neg ? -n : n;
}

#define FULL_UAH 5038000
#define ROWS 100
// Строка Xiaomi задаёт отданные 0,1 мАч, напряжение в 0,1 мВ и сопротивление.
// В качестве начальной оценки используем только участки с монотонной кривой.
static int remaining(const unsigned int *p, int uv)
{
	int v = uv / 100, left = -1;

	if (p[0] || p[(ROWS - 1)*3] != FULL_UAH / 100 ||
	    p[1] < 43000 || p[1] > 45000 || p[(ROWS - 1)*3 + 1] < 25000 ||
	    p[(ROWS - 1)*3 + 1] > 36000)
		return -EINVAL;
	for (int i = 3; i < 3*ROWS; i += 3) {
		int top = p[i-2], bottom = p[i+1];

		if (bottom > top || (bottom == top && i != (ROWS - 1)*3) ||
		    bottom < 25000 || p[i] <= p[i-3] || p[i] > FULL_UAH / 100)
			return -EINVAL;
		// При −10 °C последние два напряжения равны. На границе берём 0.
		if (bottom == top && v <= bottom)
			return 0;
		if (left < 0 && v >= bottom) {
			left = FULL_UAH - p[i-3]*100;
			if (v < top)
				left -= (int)((long long)(top-v)*(p[i]-p[i-3])*100 / (top-bottom));
		}
	}
	return left < 0 ? 0 : left;
}

static int soc_percent(int base, int delta, int full)
{
	int left = base + delta;

	if (delta < -FULL_UAH || delta > FULL_UAH)
		return -ERANGE;
	if (left <= 0)
		return 0;
	if (left >= FULL_UAH - FULL_UAH / 200)
		return full ? 100 : 99;
	return (left * 100 + FULL_UAH / 2) / FULL_UAH;
}
#endif
