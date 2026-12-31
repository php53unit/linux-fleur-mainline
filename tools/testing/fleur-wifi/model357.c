// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

struct record {
	const unsigned char *data;
	size_t size;
};

static uint32_t be32(const unsigned char *p)
{
	return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | p[2] << 8 | p[3];
}

/* Для v2 vendor_boot не заменяет отсутствующий boot. Проверяем границы
 * локального DTB отдельно от предположения об источнике буфера. */
static const unsigned char *tree(const struct record records[2])
{
	const struct record *boot = &records[0];

	if (!boot->data || boot->size < 40 || be32(boot->data) != 0xd00dfeed ||
	    be32(boot->data + 4) != boot->size)
		return NULL;
	return boot->data;
}

/* Только ветка сравнения приоритетов при уже принятых метаданных A/B. */
static const char *suffix(unsigned int a, unsigned int b)
{
	return (a & 15) >= (b & 15) ? "_a" : "_b";
}

int main(void)
{
	static unsigned char dt[256 * 1024], prior[sizeof(dt)];
	struct record records[2] = {};
	FILE *file = fopen("/dt357", "rb");
	size_t length;

	assert(file);
	length = fread(dt, 1, sizeof(dt), file);
	assert(feof(file) && !ferror(file) && length > 40);
	fclose(file);
	assert(!tree(records));
	records[1] = (struct record){ dt, length };
	assert(!tree(records));
	memcpy(prior, dt, length);
	records[0] = (struct record){ prior, length };
	assert(tree(records) == prior && tree(records) != dt);
	records[0] = (struct record){ dt, length };
	records[1] = (struct record){};
	assert(tree(records) == dt);
	records[0].size--;
	assert(!tree(records));
	assert(!strcmp(suffix(15, 14), "_a"));
	assert(!strcmp(suffix(14, 15), "_b"));
	assert(!strcmp(suffix(15, 15), "_a"));
	assert(!strcmp(suffix(0xf1, 2), "_b"));
	puts("V357_MODEL_OK sources=5 priorities=4");
	return 0;
}
