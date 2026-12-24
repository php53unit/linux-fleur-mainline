/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_AUXOUT_H
#define MIEL_AUXOUT_H

/* MT6366. Эти два регистра доступны только внутри владельца PWRAP.
 * Номер канала фиксирован, наружу отдаём лишь состояние буфера. */
#define XO_SEL 0x07b4
#define XO_DATA 0x07b6
#define XO_MASK 0x3f
#define XO_CHANNEL 5
#define XO_WCN_BIT BIT(6)

enum xo_state { XO_UNKNOWN, XO_OFF, XO_ON };

static bool xo_identity(bool board, const char *args, int len, const char *mode, int size)
{
	const char *key = "androidboot.slot_suffix=";
	const char *sep = " \t\r\n";
	const char *p;

	if (!board || !args || len <= 1 || strnlen(args, len) != len - 1 ||
	    !mode || size != sizeof("manual") || memcmp(mode, "manual", size))
		return false;
	/* Искомый параметр должен быть единственным и занимать целое слово. */
	p = strstr(args, key);
	if (!p || (p != args && !strchr(sep, p[-1])))
		return false;
	p += strlen(key);
	return !strncmp(p, "_b", 2) && (!p[2] || strchr(sep, p[2])) && !strstr(p, key);
}

static bool xo_permitted(void);
static int xo_get(char *buf, const struct kernel_param *kp);

/* Режим 0400 закрывает запись в sysfs. Разбор аргументов insmod
 * отдельно вызывает set даже при запрете записи в sysfs. */
static int xo_reject(const char *val, const struct kernel_param *kp)
{
	return -EPERM;
}

static const struct kernel_param_ops xo_ops = { .get = xo_get, .set = xo_reject };
module_param_cb(xo_wcn, &xo_ops, NULL, 0400);

static int xo_word(struct miel_view *v, u16 reg, u32 *word)
{
	int ret;

	if (reg != XO_SEL && reg != XO_DATA)
		return -EPERM;
	if (!wacs_holds(v) || !xo_permitted())
		return -EACCES;
	ret = wacs_fetch(reg, word);
	if (ret)
		return ret;
	if (!xo_permitted())
		return -EACCES;
	return *word == U16_MAX ? -EIO : 0;
}

/* CW18 окружает каждый отсчёт CW19. Блокировка Linux не исключает
 * смены канала внешним контроллером между наблюдениями. */
static int xo_measure(struct miel_view *v, enum xo_state *out)
{
	u32 first = 0, sel, data, after;
	enum xo_state state = XO_UNKNOWN;
	int i, ret;

	*out = XO_UNKNOWN;
	for (i = 0; i < 2; i++) {
		ret = xo_word(v, XO_SEL, &sel);
		if (ret)
			return ret;
		if (i && (sel & XO_MASK) != first)
			return -EAGAIN;
		first = sel & XO_MASK;
		if (first != XO_CHANNEL)
			continue;
		ret = xo_word(v, XO_DATA, &data);
		if (!ret)
			ret = xo_word(v, XO_SEL, &after);
		if (ret)
			return ret;
		if ((after & XO_MASK) != first ||
		    (i && (state == XO_ON) != !!(data & XO_WCN_BIT)))
			return -EAGAIN;
		state = data & XO_WCN_BIT ? XO_ON : XO_OFF;
	}
	ret = v->valid(v);
	if (!ret)
		*out = state;
	return ret;
}

/* Пассивный путь. Даже при ошибке освобождаем общую блокировку
 * и не публикуем первый или устаревший отсчёт. */
static int xo_passive(enum xo_state *out)
{
	struct miel_view v;
	int ret;

	*out = XO_UNKNOWN;
	if (!xo_permitted())
		return -ENODEV;
	ret = miel_pwrap_view_begin(&v);
	if (ret)
		return ret;
	ret = xo_measure(&v, out);
	v.end(&v);
	return ret;
}

static int xo_report(char *buf, const char *source)
{
	enum xo_state state;
	int ret = xo_passive(&state);

	if (ret)
		return ret;
	return sysfs_emit(buf, "MIEL_XO_V1 source=%s buffer=%s xo_signal=unknown pmic_owner=unknown rf_allowed=0\n",
			  source, state == XO_ON ? "enabled" : state == XO_OFF ? "disabled" : "unknown");
}
#endif
