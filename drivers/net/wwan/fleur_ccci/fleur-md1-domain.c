// SPDX-License-Identifier: GPL-2.0-only
/* Последовательность MD1 из spm_mtcmos_ctrl_md1 производителя MT6781. */
#include <linux/bitops.h>
#include <linux/err.h>
#include <linux/errno.h>
#include <linux/ioport.h>
#include <linux/mfd/syscon.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/regmap.h>
#include "fleur-md1-domain.h"

#define MD1_POLL_US 10
#define MD1_TIMEOUT_US 1000000
#define MD1_PWR_ON BIT(2)
#define MD1_RST_B BIT(0)
#define MD1_PROTECT0 (BIT(7) | BIT(3) | BIT(4))
#define MD1_PROTECT1 BIT(6)

static struct regmap *fleur_md1_syscon(const char *path, resource_size_t base)
{
	struct device_node *node;
	struct resource res;
	struct regmap *map;
	int ret;

	node = of_find_node_by_path(path);
	if (!node)
		return ERR_PTR(-ENODEV);
	ret = of_address_to_resource(node, 0, &res);
	if (ret || res.start != base || resource_size(&res) < 0x400 ||
	    !of_device_is_compatible(node, "syscon")) {
		of_node_put(node);
		return ERR_PTR(-EINVAL);
	}
	/* Используем ту же regmap и блокировку, что и драйвер доменов. */
	map = syscon_node_to_regmap(node);
	of_node_put(node);
	return map;
}

int fleur_md1_domain_init(struct fleur_md1_domain *domain)
{
	struct regmap *spm, *infra;

	if (!domain || !of_machine_is_compatible("xiaomi,miel") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	spm = fleur_md1_syscon("/syscon@10006000", 0x10006000);
	if (IS_ERR(spm))
		return PTR_ERR(spm);
	infra = fleur_md1_syscon("/infracfg_ao@10001000", 0x10001000);
	if (IS_ERR(infra))
		return PTR_ERR(infra);
	domain->spm = spm;
	domain->infra = infra;
	domain->faulted = false;
	return 0;
}

/* Возвращает 1 для включённого, 0 для выключенного, отрицательное значение
 * при неполном состоянии. Основной PWR_STATUS соответствует коду MT6781.
 */
int fleur_md1_domain_state(struct fleur_md1_domain *d)
{
	unsigned int pwr, ctl, iso, prot0, prot1;
	int ret;

	if (!d || !d->spm || !d->infra)
		return -ENODEV;
	ret = regmap_read(d->spm, 0x16c, &pwr);
	if (!ret)
		ret = regmap_read(d->spm, 0x300, &ctl);
	if (!ret)
		ret = regmap_read(d->spm, 0x398, &iso);
	if (!ret)
		ret = regmap_read(d->infra, 0x228, &prot0);
	if (!ret)
		ret = regmap_read(d->infra, 0x258, &prot1);
	if (ret)
		return ret;
	if ((pwr & 1) && (ctl & (MD1_PWR_ON | MD1_RST_B)) ==
	    (MD1_PWR_ON | MD1_RST_B) && !(iso & 3) &&
	    !(prot0 & MD1_PROTECT0) && !(prot1 & MD1_PROTECT1))
		return 1;
	if (!(pwr & 1) && !(ctl & (MD1_PWR_ON | MD1_RST_B)) &&
	    (iso & 3) == 3 && (prot0 & MD1_PROTECT0) == MD1_PROTECT0 &&
	    (prot1 & MD1_PROTECT1))
		return 0;
	/* Неполное состояние не позволяет безопасно включать домен. */
	pr_err_ratelimited("fleur-md1: mixed state pwr=%08x ctl=%08x iso=%08x prot0=%08x prot1=%08x\n",
			   pwr, ctl, iso, prot0, prot1);
	return -EUCLEAN;
}

static int fleur_md1_protect(struct fleur_md1_domain *d, unsigned int reg,
			      unsigned int status, unsigned int mask)
{
	unsigned int value;
	int ret = regmap_write(d->infra, reg, mask);

	if (ret)
		return ret;
	return regmap_read_poll_timeout(d->infra, status, value,
					(value & mask) == mask,
					MD1_POLL_US, MD1_TIMEOUT_US);
}

int fleur_md1_domain_off(struct fleur_md1_domain *d)
{
	unsigned int value;
	int ret;

	if (!d || d->faulted)
		return -EIO;
	ret = fleur_md1_domain_state(d);
	if (ret != 1)
		return ret < 0 ? ret : -EALREADY;
	ret = regmap_write(d->spm, 0, 0x0b160001);
	if (!ret)
		ret = fleur_md1_protect(d, 0x2a0, 0x228, BIT(7));
	if (!ret)
		ret = fleur_md1_protect(d, 0x2a0, 0x228, BIT(3) | BIT(4));
	if (!ret)
		ret = fleur_md1_protect(d, 0x2a8, 0x258, BIT(6));
	if (!ret)
		ret = regmap_clear_bits(d->spm, 0x300, MD1_PWR_ON);
	if (!ret)
		ret = regmap_read_poll_timeout(d->spm, 0x16c, value,
					       !(value & 1), MD1_POLL_US,
					       MD1_TIMEOUT_US);
	if (!ret)
		ret = regmap_set_bits(d->spm, 0x398, 3);
	if (!ret)
		ret = regmap_clear_bits(d->spm, 0x300, MD1_RST_B);
	if (!ret) {
		ret = fleur_md1_domain_state(d);
		if (ret >= 0)
			ret = ret == 0 ? 0 : -EUCLEAN;
	}
	if (ret)
		d->faulted = true;
	return ret;
}

int fleur_md1_domain_on(struct fleur_md1_domain *d)
{
	unsigned int value;
	int ret;

	if (!d || d->faulted)
		return -EIO;
	ret = fleur_md1_domain_state(d);
	if (ret != 0)
		return ret < 0 ? ret : -EALREADY;
	ret = regmap_write(d->spm, 0, 0x0b160001);
	if (!ret)
		ret = regmap_clear_bits(d->spm, 0x398, 3);
	if (!ret)
		ret = regmap_set_bits(d->spm, 0x300, MD1_RST_B);
	if (!ret)
		ret = regmap_set_bits(d->spm, 0x300, MD1_PWR_ON);
	if (!ret)
		ret = regmap_read_poll_timeout(d->spm, 0x16c, value, value & 1,
					       MD1_POLL_US, MD1_TIMEOUT_US);
	if (!ret)
		ret = regmap_write(d->infra, 0x2a4, BIT(3) | BIT(4));
	if (!ret)
		ret = regmap_write(d->infra, 0x2ac, BIT(6));
	if (!ret)
		ret = regmap_write(d->infra, 0x2a4, BIT(7));
	if (!ret) {
		ret = fleur_md1_domain_state(d);
		if (ret >= 0)
			ret = ret == 1 ? 0 : -EUCLEAN;
	}
	if (ret)
		d->faulted = true;
	return ret;
}
