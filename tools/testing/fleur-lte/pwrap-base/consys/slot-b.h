/* SPDX-License-Identifier: GPL-2.0 */
/* Ищем ровно один полный параметр. Неоднозначную строку загрузчика
 * не принимаем даже при наличии метки нового образа.
 */
static bool slot_b(const char *args, int length)
{
	const char *key = "androidboot.slot_suffix=";
	const char *wanted = "androidboot.slot_suffix=_b";
	const char *sep = " \t\n\r";
	bool found = false;

	if (!args || length <= 1 || strnlen(args, length) != length - 1)
		return false;
	while (*args) {
		size_t n;

		args += strspn(args, sep);
		n = strcspn(args, sep);
		if (!strncmp(args, key, strlen(key))) {
			if (found || n != strlen(wanted) || memcmp(args, wanted, n))
				return false;
			found = true;
		}
		args += n;
	}
	return found;
}
