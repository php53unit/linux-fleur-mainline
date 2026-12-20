// SPDX-License-Identifier: GPL-2.0-only
#ifndef FLEUR_NATIVE318_H
#define FLEUR_NATIVE318_H
#include <linux/module.h>
#include "miel-policy.h"

#include <linux/mutex.h>

struct image318 {
	u32 field[2][4]; /* SA, EA, APC0, APC1 */
};

struct session318 {
	struct mutex guard;
	struct image318 expected;
	const struct miel_bounds *mem;
	/* Владелец проверяет поколение, отсутствие DMA и состояние блокировки.
	 * До первого SET он обязан подтвердить исходный профиль и ABI прошивки. */
	int (*validate)(struct session318 *, unsigned int);
	unsigned int step;
	bool failed;
};

struct adapter318;

/* Владелец удерживает резервы и исключительный доступ на весь срок сеанса.
 * Проверка вызывается под мьютексом и не должна повторно входить в транспорт. */
typedef int (*owner318_fn)(struct adapter318 *, unsigned int);
struct adapter318 {
	struct miel_transport bus;
	struct session318 session;
	owner318_fn owner;
};

struct miel_transport *init318(struct adapter318 *adapter, const struct miel_bounds *mem,
			       const struct image318 *initial, owner318_fn validate);
#endif
