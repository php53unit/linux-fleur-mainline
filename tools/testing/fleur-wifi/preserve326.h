// SPDX-License-Identifier: GPL-2.0-only
/* Только временная память гостя. Не отображаем физический резерв CONNSYS. */
#include <linux/vmalloc.h>

static bool outside_gps326(size_t start, size_t len)
{
	/* Это проверка пересечений, а не разрешение доступа к остальной EMI. */
	if (!len || start >= SZ_4M || len > SZ_4M - start)
		return false;
	return start >= 0x88000 || start + len <= 0x58000;
}

static int check326(void)
{
	static const struct {
		size_t start, len;
		bool outside;
	} cases[] = {
		{ 0, 0x58000, true }, { 0x57fff, 2, false },
		{ 0x87fff, 2, false }, { 0x88000, 0xc8000, true },
		{ SZ_4M - 1, 1, true }, { SZ_4M - 1, 2, false },
		{ SZ_4M, 1, false }, { 1, SIZE_MAX, false },
	};
	const size_t total = 5 * SZ_1M;
	size_t i;
	u8 *buf;
	int ret = -EINVAL;

	if (bounds.conn->size != total)
		return -ERANGE;
	for (i = 0; i < ARRAY_SIZE(cases); i++)
		if (outside_gps326(cases[i].start, cases[i].len) != cases[i].outside)
			return -EINVAL;

	buf = vmalloc(total);
	if (!buf)
		return -ENOMEM;
	/* Два отрицательных контроля проверяют следы полной и укороченной очистки. */
	memset(buf, 0xa5, total);
	memset(buf, 0, total);
	if (buf[0x58000] || buf[SZ_4M])
		goto out;
	memset(buf, 0xa5, total);
	memset(buf, 0, SZ_4M);
	if (buf[0x58000] || memchr_inv(buf + SZ_4M, 0xa5, SZ_1M))
		goto out;

	for (i = 0; i < total; i++)
		buf[i] = (i % 251) + 1;
	if (!outside_gps326(0x88000, 0xc8000))
		goto out;
	memset(buf + 0x88000, 0, 0xc8000);
	for (i = 0; i < total; i++) {
		u8 expected = i >= 0x88000 && i < 0x150000 ? 0 : (i % 251) + 1;

		if (buf[i] != expected)
			goto out;
	}
	ret = 0;
	pr_info("MIEL19 V326 full=both prefix=log narrow=preserved checked=5242880 guards=8\n");
out:
	vfree(buf);
	return ret;
}
