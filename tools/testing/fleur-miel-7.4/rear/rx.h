/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef MIEL_RX_H
#define MIEL_RX_H

#include <linux/device.h>
#include <linux/videodev2.h>

enum miel_input { FRONT, REAR, BARS, N_INPUTS };
enum bank { SEN, SV };

struct mode {
	const char *name;
	u32 width, height, format;
	u8 lanes;
	bool cphy;
};

extern const struct mode modes[N_INPUTS];

static inline u32 row_bytes(const struct mode *m)
{
	return m->width / 4 * 5;
}

static inline u32 stride(const struct mode *m)
{
	return ALIGN(row_bytes(m), 16);
}

static inline u32 image_bytes(const struct mode *m)
{
	return stride(m) * m->height;
}

/* На MT6781 нумерация выхода CAMMUX не совпадает с суффиксом узла DT. */
struct route {
	u8 seninf, tg, pixels;
	u32 fmt_sel;
};

struct receiver;
struct rx_ops {
	int (*power)(struct receiver *r, bool on);
	u32 (*read)(struct receiver *r, enum bank block, u32 reg);
	void (*write)(struct receiver *r, enum bank block, u32 reg, u32 val);
	bool (*mapped)(struct receiver *r, dma_addr_t addr, size_t n);
	int (*check_input)(struct receiver *r);
	int (*source)(struct receiver *r, bool on);
};

struct receiver {
	const struct rx_ops *ops;
	struct route route[N_INPUTS];
	unsigned int input;
	bool powered, armed, feeding, fault;
	u32 old_top, old_tg, old_gate, old_mux, old_mux_ext, old_ctrl, old_ctrl_ext;
	u32 old_test[4];
};

int rx_check(struct receiver *r, dma_addr_t addr, size_t len);
int rx_start(struct receiver *r, dma_addr_t addr, size_t len);
int rx_wait(struct receiver *r, unsigned int timeout_us);
int rx_stop(struct receiver *r);

#define TOP_MUX		0x010
#define CAM_MUX(tg)	(0x400 + ((tg) / 4) * 4)
#define CAM_GATE	0x410
#define SEN_CTRL	0x200
#define SEN_CTRL_EXT	0x220
#define TM_CTL		0x608
#define TM_SIZE		0x60c
#define TM_CLK		0x610
#define TM_BLANK	0x618
#define MUX_CTRL	0xd00
#define MUX_EXT		0xd04

#define SV_EN		0x010
#define SV_FMT		0x014
#define SV_INT_EN	0x018
#define SV_STATUS	0x01c
#define SV_RESET	0x020
#define SV_CLK		0x030
#define SV_SENSOR	0x130
#define SV_VIEW		0x134
#define SV_WIDTH	0x138
#define SV_HEIGHT	0x13c
#define SV_ADDR		0x420
#define SV_XSIZE	0x430
#define SV_YSIZE	0x434
#define SV_STRIDE	0x438
#define SV_PACK		0x800
#define SV_SOF		BIT(6)
#define SV_DONE		BIT(11)
#define SV_ERRORS	(BIT(4) | BIT(5) | BIT(16) | BIT(17))
#endif
