/* SPDX-License-Identifier: GPL-2.0 */
#ifndef MIEL_OWNER_VIEW_H
#define MIEL_OWNER_VIEW_H
#include <linux/types.h>

/* Только синхронный вызов из одной задачи. После успешного begin
 * нужно вызвать end даже при ошибке. Представление не копируется. */
struct miel_view {
	int (*valid)(struct miel_view *);
	int (*read)(struct miel_view *, u16 offset, u32 *word);
	void (*end)(struct miel_view *);
};

int miel_pwrap_view_begin(struct miel_view *view);
int miel_infra_view_begin(struct miel_view *view);
#endif
