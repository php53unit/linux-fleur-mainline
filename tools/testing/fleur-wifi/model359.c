// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdio.h>
#include <strings.h>

enum route { RAM, OTHER, UNKNOWN };

/* Моделируем только выбор ветки для уже известного имени.
 * Никаких вызовов Fastboot и операций с накопителями. */
static enum route classify(int enabled, const char *name)
{
	if (!enabled || (name && !*name))
		return RAM;
	if (!name)
		return UNKNOWN;
	if (!strcasecmp(name, "boot") || !strcasecmp(name, "recovery"))
		return RAM;
	if (!strcasecmp(name, "vendor_boot"))
		return OTHER;
	return UNKNOWN;
}

int main(void)
{
	assert(classify(0, NULL) == RAM);
	assert(classify(1, "") == RAM);
	assert(classify(1, "boot") == RAM);
	assert(classify(1, "BOOT") == RAM);
	assert(classify(1, "recovery") == RAM);
	assert(classify(1, "vendor_boot") == OTHER);
	assert(classify(1, NULL) == UNKNOWN);
	puts("V359_MODEL_OK cases=7 storage_io=0 binding=unproven");
	return 0;
}
