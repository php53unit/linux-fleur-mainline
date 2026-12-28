/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef _MTK_MIEL_RR_H
#define _MTK_MIEL_RR_H

#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/of.h>

/* Miel, LK MRDUMP11, last_reboot_reason Xiaomi ARM64 с NR_CPUS=8. */
#define MIEL_RR_BASE	0x11d000
#define MIEL_RR_SIZE	2048
#define RR_SUSPEND	(320 + 380)	/* spm_suspend_data */
#define RR_CHECK	(320 + 484)	/* suspend_debug_flag */

/* Порядок кодов сохраняется между загрузками. */
static const char * const miel_rr_steps[] = {
	"seed", "deep", "core", "processors", "platform", "devices", "late",
	"noirq", "disable", "disabled", "syscore", "syscore_done", "psci_call",
	"psci_reject", "psci_return", "syscore_resume", "syscore_resumed",
	"enable", "enabled", "resume_noirq", "resume_early", "resumed", "end",
};

static inline bool miel_rr_layout(void __iomem *p)
{
	/* Учитываем обе копии PL и LK. Заголовок принадлежит загрузчику. */
	static const u32 head[] = { 0x43474244, 64, 128, 16, 192, 256, 64 };
	int i;

	for (i = 0; i < ARRAY_SIZE(head); i++)
		if (readl(p + i * 4) != head[i])
			return false;
	return readl(p + 40) == MIEL_RR_SIZE && readl(p + 44) == 320 &&
	       !readl(p + 48) && !readl(p + 60);
}

static inline void miel_rr_close(void __iomem *p)
{
	iounmap(p);
	release_mem_region(MIEL_RR_BASE, MIEL_RR_SIZE);
}

static inline void __iomem *miel_rr_open(void)
{
	static const __le32 desc[] = {
		cpu_to_le32(MIEL_RR_BASE), cpu_to_le32(MIEL_RR_SIZE),
		cpu_to_le32(1), cpu_to_le32(0xec0),
	};
	struct device_node *chosen __free(device_node) = of_find_node_by_path("/chosen");
	const void *prop;
	void __iomem *p;
	const char *lk;
	int len;

	if (!of_machine_is_compatible("xiaomi,miel") || !chosen ||
	    of_property_read_string(chosen, "mrdump,lk", &lk) || strcmp(lk, "MRDUMP11"))
		return NULL;
	prop = of_get_property(chosen, "ram_console", &len);
	if (!prop || len != sizeof(desc) || memcmp(prop, desc, len))
		return NULL;
	if (!request_mem_region(MIEL_RR_BASE, MIEL_RR_SIZE, "miel-rr"))
		return NULL;
	p = ioremap(MIEL_RR_BASE, MIEL_RR_SIZE);
	if (!p) {
		release_mem_region(MIEL_RR_BASE, MIEL_RR_SIZE);
		return NULL;
	}
	if (!miel_rr_layout(p)) {
		miel_rr_close(p);
		return NULL;
	}
	return p;
}

/* Два слова, 16 бит номера запуска, признак deep, этап и знаковый код. */
#define RR_STEP(v)	(((v) >> 8) & 31)
#define RR_DEEP		BIT(13)
#define RR_TAG(v)	((v) >> 16)

static inline bool miel_rr_read(void __iomem *p, u32 *val)
{
	u32 v = readl(p + RR_SUSPEND);
	u32 check = readl(p + RR_CHECK);

	if (v || check) {
		if (v != ~check || (v & 0xc000) != 0xc000 || !RR_TAG(v) ||
		    RR_STEP(v) >= ARRAY_SIZE(miel_rr_steps))
			return false;
	}
	*val = v;
	return true;
}

static inline bool miel_rr_write(void __iomem *p, u16 tag, bool deep, u8 step, int rc)
{
	u32 before, val, back;

	BUILD_BUG_ON(ARRAY_SIZE(miel_rr_steps) > 32);
	if (!tag || step >= ARRAY_SIZE(miel_rr_steps) ||
	    !miel_rr_layout(p) || !miel_rr_read(p, &before))
		return false;
	val = (u32)tag << 16 | 0xc000 | (deep ? RR_DEEP : 0) | step << 8 |
	      (u8)clamp(rc, -128, 127);
	/* Сброс между записями даёт недействительную пару. До SMC ждём чтения. */
	writel(val, p + RR_SUSPEND);
	writel(~val, p + RR_CHECK);
	return miel_rr_read(p, &back) && back == val;
}

#endif
