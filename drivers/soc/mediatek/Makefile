# SPDX-License-Identifier: GPL-2.0-only
ifeq ($(CONFIG_ARM64)$(CONFIG_ARCH_MEDIATEK),yy)
obj-$(CONFIG_PM_SLEEP_DEBUG) += miel-rr.o miel-lpm.o
endif
obj-$(CONFIG_MTK_CMDQ) += mtk-cmdq-helper.o
obj-$(CONFIG_MTK_DEVAPC) += mtk-devapc.o
obj-$(CONFIG_MTK_DVFSRC) += mtk-dvfsrc.o
obj-$(CONFIG_MTK_INFRACFG) += mtk-infracfg.o
obj-$(CONFIG_MTK_PMIC_WRAP) += mtk-pmic-wrap.o
obj-$(CONFIG_MTK_REGULATOR_COUPLER) += mtk-regulator-coupler.o
obj-$(CONFIG_MTK_MMSYS) += mtk-mmsys.o
obj-$(CONFIG_MTK_MMSYS) += mtk-mutex.o
obj-$(CONFIG_MTK_SVS) += mtk-svs.o
obj-$(CONFIG_MTK_SOCINFO) += mtk-socinfo.o
ifeq ($(CONFIG_ARM64)$(CONFIG_ARCH_MEDIATEK)$(CONFIG_ARM_PSCI_FW),yyy)
obj-$(CONFIG_HOTPLUG_CPU) += miel-cpuhp.o
endif
