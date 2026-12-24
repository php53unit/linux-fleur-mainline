// SPDX-License-Identifier: GPL-2.0-only
/* Одно окно BTIF для коротких WMT-команд в режиме PIO. Ни AP DMA,
 * ни линиями IRQ здесь не управляем. Владелец живёт до перезагрузки. */
#include <linux/io.h>
#include <linux/ioport.h>
#include <linux/of_platform.h>

static void __iomem *fifo410;
static int btif_open410(struct conn_hw *hw)
{
	struct device_node *np;
	struct platform_device *dev;
	struct resource port;
	u32 gate, ier, dma, lsr;
	int ret = -ENODEV;

	np = of_find_node_by_path("/btif@1100c000");
	if (!np)
		return -ENODEV;
	dev = of_find_device_by_node(np);
	if (dev || of_device_is_available(np) ||
	    !of_device_is_compatible(np, "mediatek,btif") ||
	    of_address_to_resource(np, 0, &port) ||
	    port.start != 0x1100c000 || resource_size(&port) != SZ_4K)
		goto out;
	ret = -EBUSY;
	if (fifo410 || !request_mem_region(port.start, SZ_4K, "miel-btif410"))
		goto out;
	fifo410 = ioremap(port.start, SZ_4K);
	if (!fifo410) {
		release_mem_region(port.start, SZ_4K);
		ret = -ENOMEM;
		goto out;
	}
	/* В clk-mt6781.c infra_btif — бит 31 банка INFRA0. Меняем
	 * только этот бит через CLR. Общий затвор AP_DMA не нужен. */
	ret = -EIO;
	if (hw->rd_reg(hw->ctx, CONN405_INFRA, 0x90, &gate) || gate == ~0U)
		goto out;
	if (gate & BIT(31)) {
		if (hw->wr_reg(hw->ctx, CONN405_INFRA, 0x84, BIT(31)))
			goto out;
		udelay(10);
	}
	if (hw->rd_reg(hw->ctx, CONN405_INFRA, 0x90, &gate) || (gate & BIT(31)))
		goto out;
	ier = readl(fifo410 + 4);
	dma = readl(fifo410 + 0x4c);
	lsr = readl(fifo410 + 0x14);
	ret = -EBUSY;
	if (ier || (dma & 3) || (lsr & BIT(0)) || !(lsr & BIT(6)) ||
	    (readl(fifo410 + 0x48) & 1))
		goto out;
	/* По hal_btif_hw_init. Канал свободен, не сбрасываем FIFO
	 * и не включаем прерывания ради синхронного обмена. */
	writel(0, fifo410 + 0x0c);
	writel(readl(fifo410 + 0x6c) | BIT(0), fifo410 + 0x6c);
	writel(0x18, fifo410 + 0x60);
	writel(dma | BIT(2), fifo410 + 0x4c);
	if ((readl(fifo410 + 0x4c) & 7) != 4 ||
	    !(readl(fifo410 + 0x6c) & 1) ||
	    (readl(fifo410 + 0x60) & 255) != 0x18)
		ret = -EIO;
	else
		ret = 0;
out:
	if (dev)
		put_device(&dev->dev);
	of_node_put(np);
	return ret;
}

static int btif_wait410(u32 flag, unsigned long end)
{
	unsigned int spin = 0;

	do {
		u32 status = readl(fifo410 + 0x14);

		if (status == ~0U || (status & GENMASK(4, 1)))
			return -EIO;
		if (status & flag)
			return 0;
		if (++spin < 64)
			udelay(2);
		else
			usleep_range(40, 80);
	} while (time_before(jiffies, end));
	return -ETIMEDOUT;
}

static int btif_tx410(const u8 *p, u32 n)
{
	int ret;

	if (!n || n > 16)
		return -EMSGSIZE;
	ret = btif_wait410(BIT(6), jiffies + msecs_to_jiffies(100));
	if (ret)
		return ret;
	while (n--)
		writeb(*p++, fifo410);
	return 0;
}

static int btif_rx410(u8 *p, u32 n, unsigned long end)
{
	while (n--) {
		int ret = btif_wait410(BIT(0), end);

		if (ret)
			return ret;
		*p++ = readb(fifo410);
	}
	return 0;
}
