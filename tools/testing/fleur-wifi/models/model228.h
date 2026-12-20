#include <linux/unaligned.h>
#include <linux/vmalloc.h>

/* Проверяем раскладку двух известных вариантов, без передачи данных в HIF. */
static int layout228(const u8 *data, size_t size)
{
	const u8 *common, *table;
	size_t left;
	unsigned int i;

	if (size < 36)
		return -EMSGSIZE;
	common = data + size - 36;
	if (common[0] != 14 || common[2] != 5 || common[3] != 2 || common[4] != 1)
		return -EINVAL;
	if (size - 36 < 5 * 40)
		return -EMSGSIZE;
	table = common - 5 * 40;
	left = table - data;
	for (i = 0; i < 5; i++) {
		u32 len = get_unaligned_le32(table + 40 * i + 20);

		/* Вычитание исключает переполнение суммы длин. */
		if (!len || len > left)
			return -ERANGE;
		left -= len;
	}
	return left == 140 ? 0 : -EBADMSG;
}

static const u32 sizes228[][5] = {
	{ 3568, 272, 9824, 516080, 160944 },
	{ 3568, 272, 10224, 505824, 155872 },
};

/* Вызывается после layout228. Одинаковая сумма не гарантирует
 * совпадения границ каждой секции выбранного варианта. */
static int profile238(const u8 *data, size_t size, u32 target)
{
	static const u32 addr[] = { 0x77000, 0x2013400, 0x40100000, 0xf02f0000, 0xf0386000 };
	static const u8 flags[] = { 0x27, 7, 7, 0x80, 0x80 };
	const u32 *lengths = sizes228[target == 0x6635];
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(addr); i++) {
		const u8 *entry = data + size - 236 + 40 * i;

		if (get_unaligned_le32(entry + 20) != lengths[i] ||
		    get_unaligned_le32(entry + 16) != addr[i] || entry[24] != flags[i])
			return -EBADMSG;
	}
	return 0;
}

static int run228(void)
{
	unsigned int i, j;
	u8 *data = vzalloc(691064);

	if (!data)
		return -ENOMEM;
	for (i = 0; i < 8; i++) {
		unsigned int variant = i == 1;
		size_t size = variant ? 676136 : 691064;
		u8 *common = data + size - 36;
		u8 *table = common - 200;

		common[0] = 14;
		common[2] = i == 4 ? 255 : 5;
		common[3] = 2;
		common[4] = 1;
		for (j = 0; j < 5; j++)
			put_unaligned_le32(sizes228[variant][j], table + j * 40 + 20);
		if (i == 5)
			put_unaligned_le32(U32_MAX, table + 180);
		if (i == 6)
			put_unaligned_le32(0, table + 20);
		if (i == 7)
			put_unaligned_le32(3569, table + 20);
		if (i == 2 || i == 3)
			size = i == 2 ? 35 : 235;
		printk(KERN_INFO "V228_LAYOUT %u %d\n", i,
		       layout228(common + 36 - size, size));
	}
	vfree(data);
	return 0;
}
