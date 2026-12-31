// SPDX-License-Identifier: GPL-2.0-only
#include <linux/netdevice.h>
#include <linux/of_address.h>
#include <linux/platform_device.h>
#include "session407.h"
#include "slot-b.h"
#ifdef MIEL408
#include "wmt408.h"
static bool preflight408;
#endif
#ifndef VIRT405
#include "irq278.h"
#endif

struct owner407 {
	struct start407 start;
	struct conn_hw *hw;
	struct platform_device *pdev;
	struct miel_gen4m_live406 ops;
	struct rom_live406 live;
	bool retained;
#ifdef MIEL412
	bool gps_checked;
#endif
};
static struct owner407 owner407;
static char outcome407[64] = "pending";
module_param_string(wlan407, outcome407, sizeof(outcome407), 0400);

static int check407(void *ctx)
{
	struct owner407 *o = ctx;
	struct conn_hw *hw = o->hw;
	u32 com;

	if (!hw || !o->pdev || !device_is_bound(&o->pdev->dev) ||
	    hw->reset_status(hw->ctx) != 0 ||
	    hw->rd_reg(hw->ctx, CONN405_MCU, 0x600, &com) || com != 0x1d1e)
		return -ESTALE;
	return miel_emi_check407();
}

static int use407(void *ctx)
{
	struct net_device *dev = dev_get_by_name(&init_net, "wlan0");
	int ret = -ENODEV;

	/* Не принимаем чужой интерфейс с таким же именем. */
	if (dev) {
		if (dev->ieee80211_ptr && dev->reg_state == NETREG_REGISTERED &&
		    dev->dev.parent == &owner407.pdev->dev)
			ret = 0;
		dev_put(dev);
	}
	return ret;
}

static int no_drain407(void *ctx)
{
	return -ENODATA;
}

#ifdef MIEL410
#include "stp410.inc"
#ifdef MIEL411
#include "bt411.inc"
#endif
#endif

static int enter407(const struct miel_gen4m_live406 *ops)
{
	int ret;

	owner407.start.stage = "probe";
#ifdef MIEL408
	ret = check407(&owner407);
	if (!ret)
		ret = miel_wmt_accept408(((struct conn_result *)owner407.start.ctx)->adie);
	if (ret)
		return ret;
#endif
#ifdef MIEL410
	/* Даже неуспешная команда могла дойти до MCU. Не продолжаем
	 * с неопределённым состоянием транспорта и не отключаем питание. */
	ret = start_stp410(owner407.hw);
	if (ret) {
		owner407.retained = true;
		owner407.start.stage = "quarantine";
		miel_wmt_memory_block406();
		return -EUCLEAN;
	}
#endif
	ret = miel_gen4m_live406(ops);
#ifdef MIEL410
	if (ret)
		ret = -EUCLEAN;
#endif
	if (!ret || ret == -EUCLEAN) {
		/* Нет подтверждения AXI B/R. Не возвращаем резервы другим
		 * потребителям и не делаем remove даже после ошибки probe. */
		owner407.retained = true;
		owner407.start.stage = ret ? "quarantine" : "wlan0";
#ifdef MIEL412
		/* После block406 повторная выдача резервов запрещена даже владельцу. */
		owner407.gps_checked = !ret && !check407(&owner407);
#endif
		if (miel_wmt_memory_block406())
			return -EUCLEAN;
	}
#ifdef MIEL411
	if (!ret)
		start_bt411();
#endif
	return ret;
}

static int attach407(void)
{
	struct device_node *np = of_find_node_by_path("/wifi@18000000");
	struct platform_device *p;
	struct resource csr;
	int ret;
#ifdef VIRT405
	const u64 addr = 0x240100000ULL;
#else
	const u64 addr = 0x18000000;
#endif
	if (!np || of_device_is_available(np) ||
	    !of_device_is_compatible(np, "mediatek,wifi") ||
	    of_address_to_resource(np, 0, &csr) ||
	    csr.start != addr || resource_size(&csr) != SZ_1M) {
		of_node_put(np);
		return -ENODEV;
	}
#ifdef MIEL408
	{
		struct conn_result before;

		/* Проверки OFF, сброса, ресурсов и линий до необратимого SET.
		 * После настройки повторяем их перед подачей питания. */
		preflight408 = true;
		capture405(&before);
		preflight408 = false;
		owner407.hw = NULL;
		if (before.pre_rst != 1) {
			of_node_put(np);
			return -EBUSY;
		}
	}
#endif
	p = platform_device_alloc("CONNAC", PLATFORM_DEVID_NONE);
	if (!p) {
		of_node_put(np);
		return -ENOMEM;
	}
	p->dev.of_node = np;
	ret = platform_device_add_resources(p, &csr, 1);
	if (!ret)
		ret = platform_device_add(p);
	if (ret) {
		platform_device_put(p);
		return ret;
	}
#ifndef VIRT405
	if (!miel_irq278(p)) {
		platform_device_unregister(p);
		return -EINVAL;
	}
#endif
	owner407.pdev = p;
	ret = miel_gen4m_init407();
	if (!ret && !device_is_bound(&p->dev))
		ret = -ENXIO;
	if (ret && !device_is_bound(&p->dev)) {
		platform_device_unregister(p);
		owner407.pdev = NULL;
	}
	return ret;
}

static int capture407(void *arg)
{
	struct conn_result *r = arg;

	capture405(r);
	owner407.hw = NULL;
	return owner407.retained ? (r->status == CONN_OK ? 0 : -EUCLEAN) : -EIO;
}

static int leased407(const struct miel_wmt_regions *pools, void *arg)
{
	struct owner407 *o = &owner407;
	struct miel_wmt_regions now;
	struct net_device *dev;
	const char *args;
	int len = 0;

	args = of_get_property(of_chosen, "bootargs", &len);
	if (!slot_b(args, len) || miel_wmt_memory_get(&now) ||
	    memcmp(pools, &now, sizeof(now)))
		return -EPERM;
	dev = dev_get_by_name(&init_net, "wlan0");
	if (dev) {
		dev_put(dev);
		return -EEXIST;
	}
	o->ops = (struct miel_gen4m_live406) {
		.ctx = o, .check = check407, .use = use407,
		.quiesce = no_drain407, .stopped = no_drain407,
	};
	o->live = (struct rom_live406){ .owner = &o->ops, .enter = enter407 };
	o->start = (struct start407){ .stage = "session", .init = attach407,
				       .capture = capture407, .ctx = arg };
	return miel_emi_boot407(&o->start);
}

static void run407(struct conn_result *r)
{
	struct owner407 *o = &owner407;
	const char *stage;
	int ret;

	*r = (struct conn_result){};
	ret = miel_wmt_memory_session(leased407, r);
	o->start.ctx = NULL;
	stage = o->start.stage ?: "session";
	if (r->status == CONN_UNAVAILABLE && ret)
		conn_block(r, stage);
	if (o->retained || o->pdev)
		__module_get(THIS_MODULE);
	scnprintf(outcome407, sizeof(outcome407), "%s:%d:%u", stage, ret, o->retained);
	pr_info("MIEL407 owner=%s\n", outcome407);
}
