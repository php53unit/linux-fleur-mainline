// SPDX-License-Identifier: GPL-2.0-only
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
