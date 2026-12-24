/* Гость не содержит аппаратного вызова. Состояние контроллера отдельно от ожиданий. */
#define VIRT318
static unsigned long call318(u32, u32, u32, u32, u32);
#include "native318.c"

static struct image318 device318;
static bool locked321;
static unsigned int fault318, writes318, reads318;

static unsigned long call318(u32 fid, u32 a, u32 b, u32 c, u32 d)
{
	unsigned int r, i;

	if (fid == 0xc2000261) {
		reads318++;
		if (b || c || d || a < 0x100 || a >= 0x500 ||
		    ((a & 255) != 0x6c && (a & 255) != 0x48))
			return ~0UL;
		if (fault318 == 2)
			return 2;
		if (fault318 == 3)
			return 0;
		if (fault318 == 4 && reads318 == 16)
			return ~0UL;
		r = (a & 255) == 0x48;
		i = (a >> 8) - 1;
		return device318.field[r][i];
	}
	if (fid != 0xc200050b || a || (b >> 24 != 27 && b >> 24 != 18) || c >> 24 > 1)
		return ~0UL;
	writes318++;
	if (fault318 == 5)
		return ~0UL;
	if (fault318 == 6)
		return 0;
	r = b >> 24 == 18;
	device318.field[r][0] = (b & 0xffffff) - 0x4000;
	device318.field[r][1] = (c & 0xffffff) - 0x4000;
	if (writes318 == 1)
		locked321 = false;
	if (r == 1 && !(c >> 24) && (d & BIT(31)))
		locked321 = fault318 != 8;
	device318.field[r][2 + (c >> 24)] = d & 0xffffff;
	if (fault318 == 7)
		device318.field[1 - r][0]++;
	return 0;
}

static int lease318(struct adapter318 *a, unsigned int step)
{
	if (fault318 == 1)
		return -EACCES;
	if (step == 4 && !locked321)
		return -EIO;
	return fault318 == 9 && step == 4 ? -ENODATA : 0;
}

static int check318(void)
{
	static const int errors[] = { 0, -EACCES, -EIO, -EIO, -EIO,
				      -EIO, -EIO, -EIO, -EIO, -ENODATA };
	static const unsigned int counts[] = { 4, 0, 0, 0, 0, 1, 1, 1, 4, 4 };
	unsigned int i, reads;
	struct miel_packet rx;
	int ret;

	for (fault318 = 0; fault318 < ARRAY_SIZE(errors); fault318++) {
		struct adapter318 adapter = {};
		struct image318 initial = {};
		struct miel_transport *bus;

		/* Синтетический исходный профиль запрещает доступ всем доменам. */
		for (i = 0; i < 2; i++) {
			initial.field[i][2] = 0xb6db6d;
			initial.field[i][3] = 0xb6db6d;
		}
		device318 = initial;
		if (init318(&adapter, &bounds, &initial, NULL))
			return -EINVAL;
		bus = init318(&adapter, &bounds, &initial, lease318);
		if (!bus || init318(&adapter, &bounds, &initial, lease318))
			return -EINVAL;
		reads318 = writes318 = 0;
		for (i = 0; i < 4; i++) {
			ret = bus->exchange(bus, &groups264[i], &rx);
			if (ret)
				break;
			if (memcmp(&rx, &groups264[i], sizeof(rx)))
				return -EINVAL;
		}
		if (ret != errors[fault318] || writes318 != counts[fault318] ||
		    (!fault318 && (reads318 != 128 || adapter.session.step != 4)))
			return -EINVAL;
		reads = reads318;
		if (bus->exchange(bus, &groups264[0], &rx) != -EACCES ||
		    reads318 != reads || writes318 != counts[fault318])
			return -EINVAL;
	}
	pr_info("MIEL19 V318 model=10 groups=4 reads=128 retry=blocked native=off\n");
	/* Гостевой тест не даёт разрешения на запуск радио. */
	return -EIO;
}
