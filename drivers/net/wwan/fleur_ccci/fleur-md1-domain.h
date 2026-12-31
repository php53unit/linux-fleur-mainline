/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef FLEUR_MD1_DOMAIN_H
#define FLEUR_MD1_DOMAIN_H

#include <linux/types.h>

struct regmap;
struct fleur_md1_domain {
	struct regmap *spm;
	struct regmap *infra;
	bool faulted;
};

/* Поставщик обязан удерживать владение MD1 и сериализовать переходы.
 * При ошибке перехода домен остаётся во владении поставщика.
 */
int fleur_md1_domain_init(struct fleur_md1_domain *domain);
int fleur_md1_domain_state(struct fleur_md1_domain *domain);
int fleur_md1_domain_on(struct fleur_md1_domain *domain);
int fleur_md1_domain_off(struct fleur_md1_domain *domain);
#endif
