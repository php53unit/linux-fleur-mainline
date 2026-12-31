// SPDX-License-Identifier: GPL-2.0
#include <linux/platform_device.h>

#include "clk-gate.h"
#include "clk-mtk.h"

/* Номера входов соответствуют CLK_MM из дерева Xiaomi MT6781. */
static const struct mtk_gate_regs mm0 = {
	.sta_ofs = 0x100, .set_ofs = 0x104, .clr_ofs = 0x108,
};
static const struct mtk_gate_regs mm1 = {
	.sta_ofs = 0x1a0, .set_ofs = 0x1a4, .clr_ofs = 0x1a8,
};

#define MM_GATE(_id, _name) \
	GATE_MTK(_id, "mt6781_mm_" _name, "disp_sel", &mm0, _id, \
		 &mtk_clk_gate_ops_setclr)

static const struct mtk_gate mm_clks[] = {
	MM_GATE(0, "mutex0"),
	MM_GATE(1, "apb"),
	MM_GATE(2, "ovl0"),
	MM_GATE(3, "rdma0"),
	MM_GATE(4, "ovl0_2l"),
	MM_GATE(5, "wdma0"),
	MM_GATE(6, "ccorr1"),
	MM_GATE(7, "rsz0"),
	MM_GATE(8, "aal0"),
	MM_GATE(9, "ccorr0"),
	MM_GATE(10, "color0"),
	GATE_DUMMY(11, "mt6781_mm_smi_infra"),
	MM_GATE(12, "dsc_wrap"),
	MM_GATE(13, "gamma0"),
	MM_GATE(14, "postmask0"),
	MM_GATE(15, "spr0"),
	MM_GATE(16, "dither0"),
	GATE_DUMMY(17, "mt6781_mm_smi_common"),
	MM_GATE(18, "cm0"),
	MM_GATE(19, "dsi0"),
	MM_GATE(20, "fake_eng0"),
	MM_GATE(21, "fake_eng1"),
	GATE_DUMMY(22, "mt6781_mm_smi_gals"),
	GATE_DUMMY(23, "mt6781_mm_smi_iommu"),
	GATE_MTK(24, "mt6781_mm_dsi0_domain", "disp_sel", &mm1, 0,
		 &mtk_clk_gate_ops_setclr),
	GATE_MTK(25, "mt6781_mm_26m", "disp_sel", &mm1, 10,
		 &mtk_clk_gate_ops_setclr),
};

static const struct mtk_clk_desc mm_desc = {
	.clks = mm_clks,
	.num_clks = ARRAY_SIZE(mm_clks),
};

static const struct platform_device_id mt6781_mm_ids[] = {
	{ .name = "clk-mt6781-mm", .driver_data = (kernel_ulong_t)&mm_desc },
	{ }
};
MODULE_DEVICE_TABLE(platform, mt6781_mm_ids);

static struct platform_driver mt6781_mm_driver = {
	.probe = mtk_clk_pdev_probe,
	.remove = mtk_clk_pdev_remove,
	.driver.name = "clk-mt6781-mm",
	.id_table = mt6781_mm_ids,
};
module_platform_driver(mt6781_mm_driver);
MODULE_LICENSE("GPL");
