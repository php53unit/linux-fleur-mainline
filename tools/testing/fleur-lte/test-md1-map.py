#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Проверка допуска MD1 на ARM64 virt с синтетическими тегами и реальным OF."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fleur-boot/ufs"))
from build import archive

DRIVER = HERE.parents[2] / "drivers/net/wwan/fleur_ccci/ccci_util_lib_fo.c"
PRE = r"""
#include <linux/module.h>
#include <linux/io.h>
#include <linux/of_address.h>
#include <linux/sizes.h>
#define MD_SYS1 0
static unsigned int s_g_lk_info_tag_version, s_g_tag_inf_size, s_g_tag_cnt;
static unsigned int s_g_md_usage_case, md_resv_size_list[1];
static phys_addr_t md_resv_mem_list[1];
static int lk_load_img_err_no[1], s_g_lk_ld_md_errno;
static void __iomem *s_g_lk_inf_base;
"""
TEST = r"""
static struct {
	struct _ccci_tag_v2 tags[6];
	u32 count;
	struct _modem_info image;
	struct _smem_layout nc;
	struct _csmem_item cache;
	struct _ccb_layout ccb;
} data;

#define TAG(i, key, field) do { \
	strscpy(data.tags[i].tag_name, key); \
	data.tags[i].next_tag_offset = ((i) + 1) * sizeof(data.tags[0]); \
	data.tags[i].data_offset = offsetof(typeof(data), field); \
	data.tags[i].data_size = sizeof(data.field); \
} while (0)

static int __init run_map_tests(void)
{
	struct device_node *root __free(device_node) = of_find_node_by_path("/");
	u32 base;
	bool reject;
	int i, ret;

	if (!root || of_property_read_u32(root, "test-base", &base))
		return -EINVAL;
	reject = of_property_read_bool(root, "test-reject");
	for (i = 0; i < 20; i++) {
		memset(&data, 0, sizeof(data));
		s_g_lk_inf_base = (void __iomem *)&data;
		s_g_tag_cnt = 5;
		s_g_tag_inf_size = sizeof(data);
		s_g_lk_info_tag_version = 3;
		s_g_lk_ld_md_errno = lk_load_img_err_no[0] = 0;
		s_g_md_usage_case = md_resv_size_list[0] = md_resv_mem_list[0] = 0;
		TAG(0, "hdr_count", count);
		TAG(1, "hdr_tbl_inf", image);
		TAG(2, "smem_layout", nc);
		TAG(3, "md1_bank4_cache_info", cache);
		TAG(4, "ccb_info", ccb);
		data.count = 1;
		data.image.base_addr = base;
		data.image.size = SZ_128M;
		data.image.md_type = 12;
		data.nc.base_addr = 0x8e000000;
		data.nc.total_smem_size = data.nc.ap_md1_smem_size = 0x700000;
		data.cache.csmem_buffer_addr = data.ccb.ccb_data_buffer_addr = 0x8c000000;
		data.cache.csmem_buffer_size = 0x16a0000;
		data.cache.md_offset = SZ_128M;
		data.cache.item_cnt = 4;
		data.ccb.ccb_data_buffer_size = 0x1600000;
		switch (i) {
		case 0: break;
		case 1: data.image.base_addr ^= 0x0c000000; break;
		case 2: data.image.size = 0; break;
		case 3: data.image.size = SZ_256M + 1; break;
		case 4: data.image.errno = 1; break;
		case 5: data.image.md_id = 1; break;
		case 6: data.count = 2; break;
		case 7: data.nc.ap_md1_smem_offset = 4; break;
		case 8: data.cache.md_offset = 0; break;
		case 9: data.ccb.ccb_data_buffer_size++; break;
		case 10: data.tags[1].data_size++; break;
		case 11: data.tags[2].data_offset = U32_MAX; break;
		case 12: data.tags[5] = data.tags[1]; s_g_tag_cnt++; break;
		case 13: s_g_lk_ld_md_errno = 1; break;
		case 14: lk_load_img_err_no[0] = 1; break;
		case 15: s_g_lk_info_tag_version = 2; break;
		case 16: data.tags[1].next_tag_offset = 0; break;
		case 17: data.image.base_addr |= BIT_ULL(32); break;
		case 18: data.cache.item_cnt++; break;
		case 19: data.nc.base_addr = 0x8c000000; break;
		}
		ret = fleur_md1_reserved_init();
		if (i || reject) {
			if (!ret || s_g_md_usage_case || md_resv_mem_list[0] || md_resv_size_list[0])
				return -EINVAL;
		} else if (ret || s_g_md_usage_case != 1 ||
			   md_resv_mem_list[0] != base || md_resv_size_list[0] != SZ_256M) {
			return -EINVAL;
		}
	}
	pr_info("MD1_MAP_OK base=%x reject=%d cases=%d\n", base, reject, i);
	return 0;
}
module_init(run_map_tests);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Fleur MD1 LK and reserved memory tests");
"""


def source():
    text = DRIVER.read_text()

    def part(a, b):
        start = text.index(a)
        return text[start:text.index(b, start)]

    structs = "".join(part("struct " + name + " {", "\n};") + "\n};\n" for name in
                      ("_modem_info", "_smem_layout", "_csmem_item", "_ccb_layout"))
    return (PRE + part("#define MAX_LK_INFO_SIZE", "static unsigned int s_g_md_env_rdy_flag")
            + structs + part("static int read_ccci_tag(", "static int find_ccci_tag_inf(")
            + part("static bool fleur_reserve_matches(", "static int __init collect_lk_boot_arguments(")
            + TEST)


def overlay(base, bad):
    def region(name, addr, size, flags):
        return (f'{name}@{addr:x} {{ compatible = "mediatek,{name}"; '
                f'reg = <0 0x{addr:x} 0 0x{size:x}>; {flags} }};\n')

    result = """/dts-v1/;
/plugin/;
&{/} {
    #address-cells = <2>;
    #size-cells = <2>;
    compatible = "xiaomi,miel", "mediatek,mt6781", "linux,dummy-virt";
"""
    result += f"test-base = <0x{base:x}>;\n"
    if bad:
        result += "test-reject;\n"
    result += "reserved-memory { #address-cells = <2>; #size-cells = <2>; ranges;\n"
    result += region("md_mem_usage", base, 0x8000000 if bad == "short" else 0x10000000,
                     "no-map;" if bad == "nomap" else "")
    if bad == "duplicate":
        result += region("md_mem_usage", 0xc0000000, 0x10000000, "")
    result += region("ap_md_c_smem", 0x8c000000, 0x16a0000, "no-map;")
    result += region("ap_md_nc_smem", 0x8e000000, 0x700000, "" if bad == "nc" else "no-map;")
    return result + "};\n};\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    parser.add_argument("busybox", type=Path)
    args = parser.parse_args()
    qemu = os.getenv("QEMU", "qemu-system-aarch64")
    with tempfile.TemporaryDirectory(prefix="md1-map-") as work:
        tmp = Path(work)
        (tmp / "maptest.c").write_text(source())
        (tmp / "Makefile").write_text("obj-m := maptest.o\n")
        subprocess.run(["make", "-s", "-C", args.build, "M=" + work, "ARCH=arm64",
                        "CROSS_COMPILE=aarch64-linux-gnu-", "LOCALVERSION=", "W=1",
                        "KCFLAGS=-Werror", "modules"], check=True)
        files = {d: (0o40755, b"") for d in ("bin", "dev", "proc", "sys")}
        files["bin/busybox"] = (0o100755, args.busybox.read_bytes())
        files["maptest.ko"] = (0o100600, (tmp / "maptest.ko").read_bytes())
        files["init"] = (0o100755, b"""#!/bin/busybox sh
/bin/busybox insmod /maptest.ko
exec /bin/busybox poweroff -f
""")
        (tmp / "test.gz").write_bytes(archive(files))
        cmd = [qemu, "-cpu", "cortex-a76", "-m", "768", "-nic", "none", "-nographic",
               "-no-reboot", "-kernel", args.build.resolve() / "arch/arm64/boot/Image"]
        subprocess.run(cmd + ["-machine", "virt,dumpdtb=virt.dtb"], cwd=tmp, check=True)
        for base, bad in [(0xa2000000, ""), (0xae000000, ""), (0xaa000000, "unknown"),
                          *((0xae000000, why) for why in ("short", "nomap", "duplicate", "nc"))]:
            subprocess.run(["dtc", "-@", "-I", "dts", "-O", "dtb", "-o", "map.dtbo"],
                           input=overlay(base, bad), text=True, check=True, cwd=tmp)
            subprocess.run(["fdtoverlay", "-i", "virt.dtb", "-o", "map.dtb", "map.dtbo"],
                           cwd=tmp, check=True)
            result = subprocess.run(cmd + ["-machine", "virt", "-dtb", "map.dtb", "-initrd",
                                    "test.gz", "-append", "console=ttyAMA0 rdinit=/init panic=-1"],
                                    cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=40, text=True, errors="replace")
            marker = f"MD1_MAP_OK base={base:x} reject={int(bool(bad))} cases=20"
            if result.returncode or marker not in result.stdout or "Kernel panic" in result.stdout:
                raise RuntimeError(result.stdout[-1500:])
            print(bad or "valid", marker, flush=True)


if __name__ == "__main__":
    main()
