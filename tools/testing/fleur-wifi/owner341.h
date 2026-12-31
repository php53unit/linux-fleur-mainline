// SPDX-License-Identifier: GPL-2.0-only
#include <linux/ioport.h>

#include "context341.h"

static void release341(struct resource *root, const struct miel_wmt_regions *dt)
{
	__release_region(root, dt->wifi, dt->wifi_size);
	__release_region(root, dt->conn, dt->conn_size);
}

/* При частичном захвате освобождаем только собственные диапазоны. */
static int claim341(struct resource *root, const struct miel_wmt_regions *dt)
{
	bool conn, wifi;

	if (!pools_valid(dt))
		return -EINVAL;
	conn = __request_region(root, dt->conn, dt->conn_size, "fleur341-conn", 0);
	wifi = __request_region(root, dt->wifi, dt->wifi_size, "fleur341-wlan", 0);
	if (conn && wifi)
		return 0;
	if (wifi)
		__release_region(root, dt->wifi, dt->wifi_size);
	if (conn)
		__release_region(root, dt->conn, dt->conn_size);
	if (root == &iomem_resource)
		pr_info("MIEL19 V341 iomem conn=%s wifi=%s power=untouched\n",
			conn ? "released" : "unavailable", wifi ? "released" : "unavailable");
	return -EBUSY;
}

#ifdef VIRT340
/* Только локальное дерево для проверки отката. Оно не даёт разрешений
 * на реальные ресурсы, а inspect340 здесь использует только модель. */
static int contention341(const struct miel_wmt_regions *dt)
{
	struct resource tree = { .name = "fleur341-test", .end = U64_MAX,
				 .flags = IORESOURCE_MEM };
	phys_addr_t last[] = { dt->conn + dt->conn_size - PAGE_SIZE,
			       dt->wifi + dt->wifi_size - PAGE_SIZE };
	int i, rc;

	for (i = 0; i < ARRAY_SIZE(last); i++) {
		if (!__request_region(&tree, last[i], PAGE_SIZE, "busy", 0))
			return -EINVAL;
		rc = claim341(&tree, dt);
		if (!rc)
			release341(&tree, dt);
		__release_region(&tree, last[i], PAGE_SIZE);
		if (rc != -EBUSY || tree.child)
			return -EINVAL;
	}
	if (claim341(&tree, dt))
		return -EINVAL;
	rc = inspect340(dt);
	release341(&tree, dt);
	if (rc != -EACCES || tree.child)
		return -EINVAL;
	pr_info("MIEL19 V341 isolated=2 conflict=2 rollback=ok released=2\n");
	return 0;
}
#endif

static int inspect341(const struct miel_wmt_regions *dt)
{
	int rc, after;

	rc = context341(dt);
	if (rc)
		goto reject;
#ifdef VIRT340
	rc = contention341(dt);
	if (rc)
		goto reject;
#endif
	rc = claim341(&iomem_resource, dt);
	if (rc)
		goto reject;
	/* Захват действует только внутри проверки. Прямой доступ других
	 * процессоров и отложенные DMA он не блокирует. */
	rc = context341(dt);
	if (!rc)
		rc = inspect340(dt);
	after = context341(dt);
	release341(&iomem_resource, dt);
	if (after) {
		rc = after;
		goto reject;
	}
	pr_info("FLEUR341 linux-claims=released rc=%d power=untouched\n", rc);
	return rc;
reject:
	pr_info("FLEUR341 stop=linux-reserves rc=%d power=untouched\n", rc);
	return rc;
}
