// SPDX-License-Identifier: GPL-2.0
#include <linux/errno.h>
#include <linux/init.h>
#include <linux/ioport.h>
#include <linux/io.h>
#include <linux/slab.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/overflow.h>
#include <linux/unaligned.h>

#include "md1-stop.h"

static void report_stop_status(void)
{
	struct md1_stop_status status;
	void __iomem *spm, *infra;

	/* Окна always-on из scpsys штатного MT6781. Только чтение. */
	spm = ioremap(0x10006000, 0x1000);
	if (!spm) {
		pr_warn("miel-md1: SPM mapping unavailable\n");
		return;
	}
	infra = ioremap(0x10001000, 0x1000);
	if (infra) {
		md1_read_stop_status(spm, infra, &status);
		pr_info("miel-md1: bank4=%08x:%08x:%08x:%08x\n",
			readl(infra + 0x320), readl(infra + 0x324),
			readl(infra + 0x328), readl(infra + 0x32c));
		pr_info("miel-md1: off=%u pwr=%#x ctl=%#x iso=%#x bus=%#x/%#x\n",
			md1_stopped(&status), status.power, status.control,
			status.isolation, status.bus, status.bus1);
		iounmap(infra);
	} else {
		pr_warn("miel-md1: INFRA mapping unavailable\n");
	}
	iounmap(spm);
}

static const char * const reserve_names[] = {
	"mblock-20-ccci_tag_mem",
	"mblock-21-md_mem_usage",
	"mblock-22-ap_md_nc_smem",
	"mblock-23-ap_md_c_smem",
};

static bool in_reserve(const struct resource *region, u64 base, u64 size)
{
	u64 last;

	return size && !check_add_overflow(base, size - 1, &last) &&
		base >= region->start && last <= region->end;
}

static void read_lk_tags(u64 base, u32 size, u32 count,
			 const struct resource *regions)
{
	static const char * const names[] = {
		"hdr_count", "hdr_tbl_inf", "smem_layout", "md1_bank4_cache_info",
	};
	const u8 *found[ARRAY_SIZE(names)] = {};
	u32 lengths[ARRAY_SIZE(names)] = {};
	u32 seen[64], offset = 0;
	void __iomem *mapping;
	u8 *snapshot;
	u64 nc_base;
	unsigned int i, j;

	if (!count || count > ARRAY_SIZE(seen) || size < 76)
		return;
	snapshot = kmalloc(size, GFP_KERNEL);
	if (!snapshot)
		return;
	/* Снимок только из проверенного резерва тегов LK. */
	mapping = ioremap_wc(base, size);
	if (!mapping) {
		pr_warn("miel-md1: cannot map LK tags\n");
		goto out;
	}
	memcpy_fromio(snapshot, mapping, size);
	iounmap(mapping);

	for (i = 0; i < count; i++) {
		const u8 *tag;
		u32 data, length;

		if (offset > size - 76)
			goto malformed;
		for (j = 0; j < i; j++)
			if (seen[j] == offset)
				goto malformed;
		seen[i] = offset;
		tag = snapshot + offset;
		if (!memchr(tag, 0, 64))
			goto malformed;
		data = get_unaligned_le32(tag + 64);
		length = get_unaligned_le32(tag + 68);
		if (data > size || length > size - data)
			goto malformed;
		for (j = 0; j < ARRAY_SIZE(names); j++) {
			if (strcmp(tag, names[j]))
				continue;
			if (found[j])
				goto malformed;
			found[j] = snapshot + data;
			lengths[j] = length;
		}
		offset = get_unaligned_le32(tag + 72);
	}

	if (lengths[0] != 4 || get_unaligned_le32(found[0]) != 1 ||
	    lengths[1] != 24 || found[1][12] || found[1][13] ||
	    lengths[2] != 40 || lengths[3] != 24)
		goto malformed;

	if (check_add_overflow(get_unaligned_le64(found[2]),
			       (u64)get_unaligned_le32(found[2] + 8), &nc_base))
		goto malformed;
	pr_info("miel-md1: image base=%#llx size=%#x within-reserve=%u\n",
		get_unaligned_le64(found[1]), get_unaligned_le32(found[1] + 8),
		in_reserve(&regions[1], get_unaligned_le64(found[1]),
			   get_unaligned_le32(found[1] + 8)));
	pr_info("miel-md1: nc-shmem base=%#llx size=%#x within-reserve=%u\n",
		nc_base, get_unaligned_le32(found[2] + 12),
		in_reserve(&regions[2], nc_base, get_unaligned_le32(found[2] + 12)));
	pr_info("miel-md1: c-shmem base=%#llx size=%#x within-reserve=%u\n",
		get_unaligned_le64(found[3]), get_unaligned_le32(found[3] + 12),
		in_reserve(&regions[3], get_unaligned_le64(found[3]),
			   get_unaligned_le32(found[3] + 12)));
	goto out;

malformed:
	pr_warn("miel-md1: unsupported LK tag layout (record %u; selected lengths %u/%u/%u/%u)\n",
		i, lengths[0], lengths[1], lengths[2], lengths[3]);
out:
	kfree(snapshot);
}

static int __init miel_md1_diag_init(void)
{
	struct resource regions[ARRAY_SIZE(reserve_names)];
	struct device_node *reserved, *node, *chosen;
	const u8 *info;
	u64 tag_base;
	u32 tag_size, hif = 0;
	bool valid = true, all_no_map = true, tag_no_map = false;
	int len, i, j, ret;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;

	report_stop_status();
	reserved = of_find_node_by_path("/reserved-memory");
	for (i = 0; i < ARRAY_SIZE(reserve_names); i++) {
		node = of_get_child_by_name(reserved, reserve_names[i]);
		ret = node ? of_address_to_resource(node, 0, &regions[i]) : -ENOENT;
		if (ret) {
			pr_warn("miel-md1: %s missing or invalid\n", reserve_names[i]);
			valid = false;
		} else {
			bool no_map = of_property_read_bool(node, "no-map");

			all_no_map &= no_map;
			if (!i)
				tag_no_map = no_map;
			pr_info("miel-md1: %s %pR no-map=%u\n",
				reserve_names[i], &regions[i], no_map);
		}
		of_node_put(node);
	}
	of_node_put(reserved);

	if (valid)
		for (i = 0; i < ARRAY_SIZE(regions); i++)
			for (j = 0; j < i; j++)
				if (resource_overlaps(&regions[i], &regions[j]))
					valid = false;

	node = of_find_compatible_node(NULL, NULL, "mediatek,mddriver");
	if (node) {
		of_property_read_u32(node, "mediatek,mdhif_type", &hif);
		pr_info("miel-md1: mddriver available=%u hif=%#x\n",
			of_device_is_available(node), hif);
		of_node_put(node);
	}

	chosen = of_find_node_by_path("/chosen");
	info = of_get_property(chosen, "ccci,modem_info_v2", &len);
	if (!info || len < 32) {
		pr_warn("miel-md1: LK modem_info_v2 missing or truncated\n");
		goto out;
	}

	/* LK передаёт структуру little-endian внутри свойства DT. */
	tag_base = get_unaligned_le64(info);
	tag_size = get_unaligned_le32(info + 8);
	pr_info("miel-md1: LK tag=%#llx size=%#x error=%d version=%u count=%u flags=%#x md1_error=%d\n",
		tag_base, tag_size, (s32)get_unaligned_le32(info + 12),
		get_unaligned_le32(info + 16), get_unaligned_le32(info + 20),
		get_unaligned_le32(info + 24), (s32)get_unaligned_le32(info + 28));

	valid = valid && in_reserve(&regions[0], tag_base, tag_size);
	pr_info("miel-md1: reserve-layout=%s all-no-map=%u\n",
		valid ? "valid" : "invalid", valid && all_no_map);
	if (valid && tag_no_map && get_unaligned_le32(info + 16) == 3 &&
	    !get_unaligned_le32(info + 12) && !get_unaligned_le32(info + 28))
		read_lk_tags(tag_base, tag_size, get_unaligned_le32(info + 20), regions);
out:
	of_node_put(chosen);
	return 0;
}

static void __exit miel_md1_diag_exit(void)
{
}

module_init(miel_md1_diag_init);
module_exit(miel_md1_diag_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Passive Xiaomi miel MD1 device tree diagnostics");
