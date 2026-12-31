// SPDX-License-Identifier: GPL-2.0-only
/* Только метаданные LK. Память модема и регистры не изменяются. */
#include <linux/io.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/of_address.h>
#include <linux/unaligned.h>

static void __iomem *tags;
static u32 length, count;

static int find_tag(const char *name, void *out, u32 size)
{
	u32 i, off = 0;
	u8 hdr[76];

	for (i = 0; i < count; i++) {
		u32 data, len, next;

		if (off > length || sizeof(hdr) > length - off)
			return -EINVAL;
		memcpy_fromio(hdr, tags + off, sizeof(hdr));
		if (!memchr(hdr, 0, 64))
			return -EINVAL;
		data = get_unaligned_le32(hdr + 64);
		len = get_unaligned_le32(hdr + 68);
		next = get_unaligned_le32(hdr + 72);
		if (data > length || len > length - data)
			return -EINVAL;
		if (!strcmp(hdr, name)) {
			if (len < size)
				return -EMSGSIZE;
			memcpy_fromio(out, tags + data, size);
			return 0;
		}
		off = next;
	}
	return -ENOENT;
}

static int __init fleur_md1_tags_init(void)
{
	struct device_node *node, *chosen;
	struct resource res;
	const u8 *info;
	u64 base;
	u8 buf[40];
	int len, ret, i;
	u32 version, n;

	if (!of_machine_is_compatible("xiaomi,fleur") ||
	    !of_machine_is_compatible("mediatek,mt6781"))
		return -ENODEV;
	chosen = of_find_node_by_path("/chosen");
	if (!chosen)
		return -ENODEV;
	info = of_get_property(chosen, "ccci,modem_info_v2", &len);
	if (!info || len < 28) {
		of_node_put(chosen);
		return -EINVAL;
	}
	base = get_unaligned_le64(info);
	length = get_unaligned_le32(info + 8);
	version = get_unaligned_le32(info + 16);
	count = get_unaligned_le32(info + 20);
	of_node_put(chosen);
	if (version != 3 || !length || length > 65536 ||
	    !count || count > length / 76)
		return -EINVAL;
	node = of_find_compatible_node(NULL, NULL, "mediatek,ccci_tag_mem");
	if (!node)
		return -ENODEV;
	ret = of_address_to_resource(node, 0, &res);
	if (!of_property_read_bool(node, "no-map"))
		ret = -EINVAL;
	of_node_put(node);
	if (ret || base < res.start || base > res.end ||
	    length - 1 > res.end - base)
		return -EINVAL;

	tags = ioremap_wc(base, length);
	if (!tags)
		return -ENOMEM;
	ret = find_tag("hdr_count", &n, sizeof(n));
	if (!ret && n > 0 && n <= 4) {
		u8 headers[4 * 24];

		ret = find_tag("hdr_tbl_inf", headers, n * 24);
		if (!ret)
			for (i = 0; i < n; i++) {
				u8 *h = headers + i * 24;

				pr_info("fleur-md1-tags: md=%u base=%llx size=%x status=%d type=%u ver=%u\n",
					h[12], get_unaligned_le64(h),
					get_unaligned_le32(h + 8), (s8)h[13], h[14], h[15]);
			}
	}
	if (!find_tag("smem_layout", buf, 40))
		pr_info("fleur-md1-tags: smem=%llx ap_md1_off=%x size=%x total=%x\n",
			get_unaligned_le64(buf), get_unaligned_le32(buf + 8),
			get_unaligned_le32(buf + 12), get_unaligned_le32(buf + 32));
	if (!find_tag("ccb_info", buf, 16))
		pr_info("fleur-md1-tags: ccb=%llx size=%x\n",
			get_unaligned_le64(buf), get_unaligned_le32(buf + 8));
	if (!find_tag("md1_bank4_cache_info", buf, 24))
		pr_info("fleur-md1-tags: bank4=%llx offset=%x size=%x count=%u\n",
			get_unaligned_le64(buf), get_unaligned_le32(buf + 8),
			get_unaligned_le32(buf + 12), get_unaligned_le32(buf + 16));
	pr_info("fleur-md1-tags: version=%u count=%u size=%u header_result=%d\n",
		version, count, length, ret);
	iounmap(tags);
	return 0;
}
static void __exit fleur_md1_tags_exit(void) {}
module_init(fleur_md1_tags_init);
module_exit(fleur_md1_tags_exit);
MODULE_LICENSE("GPL");
