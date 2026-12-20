// SPDX-License-Identifier: GPL-2.0-only
#include <linux/ioport.h>

/* Поставщик WMT подтверждает расположение, но не сериализует клиентов.
 * Проверяем ссылки во всех позициях, включая второй и последующие пулы. */
static int refs341(struct device_node *client, phandle conn, phandle wifi)
{
	int i, count = of_property_count_u32_elems(client, "memory-region");
	u32 id;

	if (count <= 0)
		return -EINVAL;
	for (i = 0; i < count; i++) {
		if (of_property_read_u32_index(client, "memory-region", i, &id))
			return -EINVAL;
		if (id == conn || id == wifi)
			return -EBUSY;
	}
	return 0;
}

static bool single341(struct device_node *client, phandle target)
{
	u32 id;

	return of_property_count_u32_elems(client, "memory-region") == 1 &&
	       !of_property_read_u32(client, "memory-region", &id) && id == target;
}

static int context341(const struct miel_wmt_regions *dt)
{
	struct miel_wmt_regions now;
	struct device_node *a = of_find_node_by_path("/reserved-memory/consys-reserve-memory");
	struct device_node *b = of_find_node_by_path("/reserved-memory/wifi-reserve-memory");
	struct device_node *c = of_find_node_by_path("/consys@18002000");
	struct device_node *w = of_find_node_by_path("/wifi@18000000");
	struct device_node *np;
	int rc = -ESTALE;

	if (!a || !b || !a->phandle || !b->phandle || a->phandle == b->phandle ||
	    !c || !w || of_device_is_available(c) || of_device_is_available(w) ||
	    bound339(c) || bound339(w) || miel_wmt_memory_get(&now) ||
	    memcmp(dt, &now, sizeof(now)) || !pools_valid(&now) ||
	    !single341(c, a->phandle) ||
	    !single341(w, b->phandle))
		goto out;
	rc = 0;
	for_each_node_with_property(np, "memory-region") {
		if (!of_device_is_available(np))
			continue;
		rc = refs341(np, a->phandle, b->phandle);
		if (rc) {
			pr_info("FLEUR341 stop=memory-client node=%pOF rc=%d\n", np, rc);
			of_node_put(np);
			break;
		}
	}
out:
	of_node_put(w);
	of_node_put(c);
	of_node_put(b);
	of_node_put(a);
	return rc;
}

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
