// SPDX-License-Identifier: GPL-2.0-only
#ifdef MIEL_REAR
#define MIEL_NAME "miel-rear"
#else
#define MIEL_NAME "miel-front"
#endif
#define pr_fmt(fmt) MIEL_NAME ": " fmt
#include <linux/kthread.h>
#include <linux/miscdevice.h>
#include <linux/completion.h>
#include <linux/scatterlist.h>
#include <linux/vmalloc.h>
#include <linux/i2c.h>
#include <linux/clk-provider.h>
#include <linux/clkdev.h>
#include <linux/gpio/consumer.h>
#include <linux/gpio/driver.h>
#include <linux/gpio/legacy.h>
#include <linux/of_platform.h>
#include <linux/sizes.h>
#ifdef MIEL_REAR
#define INPUT REAR
#define WIDTH 3968U
#define HEIGHT 2944U
enum cam_line { RESET, AVDD, DVDD, PDN, N_LINES };
#else
#define INPUT FRONT
#define WIDTH 2304U
#define HEIGHT 1696U
enum cam_line { RESET, AVDD, DVDD, N_LINES };
#endif
#define LINE (WIDTH * 5 / 4)
#define PITCH ALIGN(LINE, 16)
#define FRAME (PITCH * HEIGHT)
#define HEAD SZ_64K
#define TOTAL PAGE_ALIGN(FRAME + HEAD + SZ_256K)
#include <linux/clk.h>
#include <linux/crc32.h>
#include <linux/delay.h>
#include <linux/dma-mapping.h>
#include <linux/iommu.h>
#include <linux/iopoll.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_domain.h>
#include <linux/pm_runtime.h>
#include "miel.h"
#include "rx.h"
#include "miel-cam-power.h"
static int before_enable(struct receiver *rx);
#define SV_HEADER_CTL 0x800
#define SV_HEADER_ADDR 0x804
#include "hw-rx.inc"

#include "sensor.h"
#include "sensor-bus.h"
#define PORT ((13 << 5) | 6)
#define PORT_REG (0x380 + 6 * 4)
#define CAM_BITS (BIT(0) | BIT(6) | BIT(7) | BIT(8) | GENMASK(12, 10) | BIT(19))
struct saved_field { void __iomem *addr; u32 mask, old; };


struct probe_state {
	struct receiver rx;
	struct device *dev;
	struct device *cam, *csi;
	struct clk *clk;
	void __iomem *sv, *sen, *phy, *larb, *cg, *spm, *top;
	struct sg_table *sgt, *other;
	struct saved_field back[80];
	unsigned int nr;
	bool overflow;
	dma_addr_t dma, other_dma;
	u32 status;
	bool pinned, issued;
};

struct input_port {
	u32 common, lane0, lane1, top, select, id;
};

/* Пары банков RxA/RxB и общий банк соответствуют CSI0/CSI1, не номеру TG. */
static const struct input_port ports[] = {
	[FRONT] = {0x6000, 0x4000, 0x5000, 0x64, 1, 2},
	[REAR]  = {0x3000, 0x0000, 0x1000, 0x60, 2, 0},
};

static bool iommu_ready(struct device *dev)
{
	struct iommu_fwspec *fw = dev_iommu_fwspec_get(dev);
	struct iommu_domain *dom = iommu_get_domain_for_dev(dev);

	return fw && fw->num_ids == 1 && fw->ids[0] == PORT &&
	       device_iommu_mapped(dev) && dom && iommu_is_dma_domain(dom);
}

static bool translation_ok(struct probe_state *s)
{
	struct iommu_domain *dom = iommu_get_domain_for_dev(s->dev);
	struct sg_page_iter it;
	size_t off = 0;

	if (!iommu_ready(s->dev) || !s->dma || !IS_ALIGNED(s->dma, PAGE_SIZE) ||
	    s->dma > U32_MAX - (TOTAL - 1) ||
	    (readl(s->larb + PORT_REG) & 0xff01) != 1)
		return false;

	/* Проверяем и сторожевые области. Физический адрес в IMGO не передаём. */
	for_each_sgtable_page(s->sgt, &it, 0) {
		if (off >= TOTAL || iommu_iova_to_phys(dom, s->dma + off) !=
		    page_to_phys(sg_page_iter_page(&it)))
			return false;
		off += PAGE_SIZE;
	}
	return off == TOTAL;
}

static int ctrl_check(struct probe_state *s)
{
	u32 power = readl(s->spm + 0x16c) & readl(s->spm + 0x170);
	u32 top = readl(s->top + 0xb0);

	if ((power & (BIT(23) | BIT(6))) != (BIT(23) | BIT(6)) ||
	    !miel_power_ready(readl(s->spm + 0x35c)) ||
	    !miel_power_ready(readl(s->spm + 0x318)) ||
	    (top & 0x83008300) != 0x02000200 ||
	    (readl(s->top + 0xd0) & 0x8f00) != 0x100)
		return -EHOSTDOWN;
	if ((readl(s->cg) & CAM_BITS) ||
	    (readl(s->larb + PORT_REG) & 0xff01) != 1)
		return -EIO;
	return 0;
}

static int check_ports(struct probe_state *s)
{
	int i;

	for (i = FRONT; i <= REAR; i++) {
		const struct input_port *p = &ports[i];
		void __iomem *top = s->sen + p->top;
		void __iomem *ctrl = s->sen + p->id * SZ_4K + SEN_CTRL;
		u32 old = readl(top), sel = (old & ~3U) | p->select;
		void __iomem *mux = s->sen + TOP_MUX;
		void __iomem *dst = s->sen + CAM_MUX(7);
		u32 src_old = readl(mux), dst_old = readl(dst);
		u32 src_sel = (src_old & ~0xfU) | p->id, dst_sel = dst_old & ~(0xfU << 24);
		u32 a, b, c, got;
		bool connected;

		if ((readl(ctrl) & 1) || old == U32_MAX || (readl(s->sen + CAM_GATE) & BIT(7)))
			return -EBUSY;
		a = readl(s->phy + p->lane0 + 4);
		b = readl(s->phy + p->lane1 + 4);
		c = readl(s->phy + p->common + 0x18);
		if (a == U32_MAX || b == U32_MAX || c == U32_MAX)
			return -ENXIO;
		/* Проверка коммутатора при отключённых линиях. Не менять калибровку RX. */
		writel(sel, top);
		got = readl(top);
		writel(src_sel, mux);
		writel(dst_sel, dst);
		connected = readl(mux) == src_sel && readl(dst) == dst_sel;
		writel(dst_old, dst);
		writel(src_old, mux);
		writel(old, top);
		if (!connected || readl(mux) != src_old || readl(dst) != dst_old ||
		    readl(top) != old || got != sel)
			return -EIO;
		dev_info(s->dev, "%s CSI%u -> SENINF%u -> MUX0 -> CAMMUX7 %s x%u banks=%08x/%08x/%08x switch=%x->%x->%x\n",
			 modes[i].name, i == FRONT, p->id, modes[i].cphy ? "C-PHY" : "D-PHY",
			 modes[i].lanes, a, b, c, old, got, old);
	}
	return 0;
}

static struct probe_state *state(struct receiver *rx)
{
	return container_of(rx, struct probe_state, rx);
}

static int already_on(struct receiver *rx, bool on)
{
	return on ? ctrl_check(state(rx)) : 0;
}

static bool mapped(struct receiver *rx, dma_addr_t addr, size_t n)
{
	struct probe_state *s = state(rx);

	return rx->input == INPUT && addr == s->dma + HEAD &&
	       n == FRAME && translation_ok(s);
}

static u32 getreg(struct receiver *rx, enum bank bank, u32 off)
{
	struct probe_state *s = state(rx);
	u32 v = readl((bank == SV ? s->sv : s->sen) + off);

	if (s->issued && bank == SV && off == SV_STATUS) {
				s->status |= v;
	}
	return v;
}

static void putreg(struct receiver *rx, enum bank bank, u32 off, u32 v)
{
	struct probe_state *s = state(rx);

	writel(v, (bank == SV ? s->sv : s->sen) + off);
}

#include "csi.h"
static const struct rx_ops hw = {
	.check_input = check_input, .source = source,
	.power = already_on, .mapped = mapped, .read = getreg, .write = putreg,
};

static int before_enable(struct receiver *rx)
{
	struct probe_state *s = state(rx);
	void __iomem *v = s->sv;

	/* На MT6781 0x800 включает заголовок кадра. Оставляем его выключенным,
	 * а запасной адрес задаём внутри проверяемой защитной области. */
	writel(lower_32_bits(s->dma + PAGE_SIZE), v + SV_HEADER_ADDR);
	if (readl(v + SV_HEADER_CTL) & 1 ||
	    readl(v + SV_HEADER_ADDR) != s->dma + PAGE_SIZE)
		return -EIO;
	/* FIFO CAMSV4. Старшие биты STRIDE управляют длиной пакета на шине. */
	writel(0x80000080, v + 0x43c);
	writel(0x00400030, v + 0x440);
	writel(0x00200010, v + 0x444);
	/* Четыре пикселя за такт. В CAMSV формат входа и разрядность упаковки раздельны. */
	writel((readl(v + 0x4c) & ~0x7fU) | 0x49, v + 0x4c);
	writel((readl(v + 0x2d0) & ~0x1f0000U) | 0xe0000, v + 0x2d0);
	writel(0x08070000 | PITCH, v + SV_STRIDE);
	dev_info(s->dev, "IMGO addr_match=%d x=%u y=%u stride=%08x TG=%08x/%08x FBC=%08x\n",
		 readl(v + SV_ADDR) == s->dma + HEAD,
		 readl(v + SV_XSIZE), readl(v + SV_YSIZE), readl(v + SV_STRIDE),
		 readl(v + SV_WIDTH), readl(v + SV_HEIGHT), readl(v + 0xa00));
	if (ctrl_check(s) || !translation_ok(s) ||
	    readl(v + SV_ADDR) != s->dma + HEAD ||
	    readl(v + SV_XSIZE) != LINE - 1 || readl(v + SV_YSIZE) != HEIGHT - 1 ||
	    (readl(v + SV_STRIDE) & 0xffff) != PITCH ||
	    readl(v + SV_WIDTH) != (WIDTH << 16) || readl(v + SV_HEIGHT) != (HEIGHT << 16) ||
	    readl(v + 0x428) || readl(v + 0x448) || (readl(v + 0xa00) & BIT(15)))
		return -EIO;
	dma_wmb();
	s->issued = true;
	return 0;
}

/* Кадр для клиента заполняется только после возврата слота читателем. */
static DECLARE_COMPLETION(kick);
static DECLARE_COMPLETION(reply);
static DECLARE_COMPLETION(ended);
static DEFINE_MUTEX(exchange);
static DEFINE_MUTEX(controls_lock);
static atomic_t busy = ATOMIC_INIT(0);
static bool closing, started, broken;
static int stream_error;
static u8 *out;
static struct metadata info;

/* Пока CAMSV заполняет второй буфер, первый доступен процессору.
 * У каждого своя проверенная область IOMMU с защитой с двух сторон. */
static int rearm(struct probe_state *s)
{
	void __iomem *sv = s->sv;
	u32 en = readl(sv + SV_EN);

	if (readl(sv + SV_VIEW) & 1 || ctrl_check(s))
		return -EIO;
	writel(lower_32_bits(s->dma + PAGE_SIZE), sv + SV_HEADER_ADDR);
	writel(lower_32_bits(s->dma + HEAD), sv + SV_ADDR);
	writel(en & ~BIT(30), sv + SV_EN);
	writel(en | BIT(30), sv + SV_EN);
	if (readl(sv + SV_ADDR) != s->dma + HEAD ||
	    readl(sv + SV_HEADER_ADDR) != s->dma + PAGE_SIZE ||
	    (readl(sv + SV_STATUS) & SV_ERRORS))
		return -EIO;
	s->status = 0;
	dma_wmb();
	writel(3, sv + SV_VIEW);
	return 0;
}

static int receive_frames(struct probe_state *s, u8 fill)
{
	struct receiver *rx = &s->rx;
	unsigned long last = jiffies;
	struct sg_page_iter it;
	int ret;

	while (!READ_ONCE(closing)) {
		unsigned int n = 0;
		bool deliver;

		ret = rx_wait(rx, 320000);
		writel(0, s->sv + SV_VIEW);
		readl(s->sv + SV_VIEW);
		if (ret || s->status & SV_ERRORS || readl(s->sv + 0x1a8) != WIDTH * HEIGHT) {
			dev_err(s->dev, "capture failed n=%u status=%x pixels=%x err=%d\n",
				meta.sequence, s->status, readl(s->sv + 0x1a8), ret);
			report_input(s);
			return ret ?: -EPROTO;
		}
		if (READ_ONCE(closing))
			break;
		if (time_after(jiffies, last + msecs_to_jiffies(2400)))
			return -ETIMEDOUT;
		if (!display_on(board_live) || ready(board_live))
			return -EHOSTDOWN;
		swap(s->sgt, s->other);
		swap(s->dma, s->other_dma);
		ret = rearm(s);
		if (ret)
			return ret;

		/* Отстающий читатель не удерживает DMA и не получает дубликаты.
		 * До возврата kick предыдущее содержимое out и info неизменно. */
		deliver = try_wait_for_completion(&kick);
		dma_sync_sgtable_for_cpu(s->dev, s->other, DMA_BIDIRECTIONAL);
		for_each_sgtable_page(s->other, &it, 0) {
			u8 *src = page_address(sg_page_iter_page(&it));
			unsigned int taken = 0;

			if (n >= HEAD && n < HEAD + FRAME) {
				taken = min_t(unsigned int, PAGE_SIZE, HEAD + FRAME - n);
				if (deliver)
					memcpy(out + n - HEAD, src, taken);
			}
			if (taken < PAGE_SIZE && memchr_inv(src + taken, fill, PAGE_SIZE - taken))
				ret = -EOVERFLOW;
			n += PAGE_SIZE;
		}
		dma_sync_sgtable_for_device(s->dev, s->other, DMA_BIDIRECTIONAL);
		if (ret || n != TOTAL)
			return ret ?: -EIO;
		meta.sequence++;
		if (deliver) {
			WRITE_ONCE(vcm_progress, time_us());
			info = meta;
			last = jiffies;
			complete(&reply);
		}
		mutex_lock(&controls_lock);
		ret = apply_controls();
		mutex_unlock(&controls_lock);
		if (ret)
			return ret;
	}
	return 0;
}

static int inspect_and_run(struct probe_state *s)
{
	struct receiver *rx = &s->rx;
	struct device *dev = s->dev;
	int ret, halt;
	struct sg_page_iter it;
	u8 fill = 0xa5;

	ret = check_ports(s);
	if (ret)
		return ret;
	rx->ops = &hw;
	rx->input = INPUT;
	rx->route[INPUT] = (struct route){ ports[INPUT].id, 7, 2, 1 };
	ret = reset_sv(rx);
	dev_info(dev, "reset rc=%d ctl=%x\n", ret, readl(s->sv + SV_RESET));
	if (ret)
		return ret;
	for (int i = 0; i < 2; i++) {
		if (i) {
			s->other = s->sgt;
			s->other_dma = s->dma;
		}
		s->sgt = dma_alloc_noncontiguous(dev, TOTAL, DMA_BIDIRECTIONAL, GFP_KERNEL, 0);
		if (!s->sgt) {
			ret = -ENOMEM;
			goto free;
		}
		s->dma = sg_dma_address(s->sgt->sgl);
		if (!translation_ok(s)) {
			ret = -ERANGE;
			goto free;
		}
		dev_info(dev, "verified %lu pages L13.6 DMA32\n", TOTAL / PAGE_SIZE);
		dma_sync_sgtable_for_cpu(dev, s->sgt, DMA_BIDIRECTIONAL);
		for_each_sgtable_page(s->sgt, &it, 0)
			memset(page_address(sg_page_iter_page(&it)), fill, PAGE_SIZE);
		dma_sync_sgtable_for_device(dev, s->sgt, DMA_BIDIRECTIONAL);
	}
	ret = rx_start(rx, s->dma + HEAD, FRAME);
	if (!ret)
		ret = receive_frames(s, fill);
	halt = rx_stop(rx);
	restore_phy(s);
	if (s->issued && (halt || rx->fault || readl(s->sv + SV_RESET) & 1 ||
	  readl(s->sv + SV_VIEW) & 1 || readl(s->sen + TM_CTL) & 1)) {
		s->pinned = broken = true;
		__module_get(THIS_MODULE);
		dev_err(dev, "STOP failed: keeping module and DMA mapping pinned\n");
		return -EIO;
	}
	ret = ret ?: halt;
	if (!ret && (s->status & SV_ERRORS))
		ret = -EIO;

free:
	if (s->other)
		dma_free_noncontiguous(dev, TOTAL, s->other, DMA_BIDIRECTIONAL);
	if (s->sgt)
		dma_free_noncontiguous(dev, TOTAL, s->sgt, DMA_BIDIRECTIONAL);
	return ret;
}

static int trial(struct probe_state *s)
{
	struct device *dev = s->dev;
	u32 gate, old;
	int ret;

	dev_info(dev, "CAM=%08x CSI=%08x CG=%08x L13.6=%08x\n",
		 readl(s->spm + 0x35c), readl(s->spm + 0x318), readl(s->cg),
		 readl(s->larb + PORT_REG));
	ret = ctrl_check(s);
	if (ret)
		return ret;
	old = readl(s->sen + CAM_GATE);
	dev_info(dev, "idle EN=%08x TG=%08x VF=%08x mux=%08x gate=%08x TM=%08x\n",
		 readl(s->sv + SV_EN), readl(s->sv + SV_SENSOR), readl(s->sv + SV_VIEW),
		 readl(s->sen + MUX_CTRL), old, readl(s->sen + TM_CTL));
	if ((readl(s->sv + SV_EN) & 0x11) || (readl(s->sv + SV_SENSOR) & 1) ||
	    (readl(s->sv + SV_VIEW) & 1) || (readl(s->sen + MUX_CTRL) & 1) ||
	    (readl(s->sen + TM_CTL) & 1) || (readl(s->sen + SEN_CTRL) & 1) ||
	    (readl(s->sen + 2 * SZ_4K + SEN_CTRL) & 1))
		return -EBUSY;
	/* На Miel сброс CAMMUX даёт 0xffff даже при выключенных TG и MUX.
	 * Любую иную занятую конфигурацию оставляем нетронутой. */
	if ((old & BIT(7)) && old != 0xffff)
		return -EBUSY;
	gate = old & ~BIT(7);
	writel(gate, s->sen + CAM_GATE);
	ret = readl(s->sen + CAM_GATE) == gate ? inspect_and_run(s) : -EIO;
	if (!s->pinned) {
		writel(old, s->sen + CAM_GATE);
		if (readl(s->sen + CAM_GATE) != old)
			return -EIO;
	}
	return ret;
}

static int exercise(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct probe_state *s;
	int ret, err;

	if (!of_machine_is_compatible("xiaomi,miel") ||
	    !iommu_ready(dev) || dma_set_mask_and_coherent(dev, DMA_BIT_MASK(32)))
		return -ENODEV;
	s = devm_kzalloc(dev, sizeof(*s), GFP_KERNEL);
	if (!s)
		return -ENOMEM;
	s->dev = dev;
	s->sv = devm_platform_ioremap_resource_byname(pdev, "camsv");
	s->sen = devm_platform_ioremap_resource_byname(pdev, "seninf");
	s->phy = devm_platform_ioremap_resource_byname(pdev, "csi");
	if (IS_ERR(s->sv) || IS_ERR(s->sen) || IS_ERR(s->phy))
		return -EBUSY;
	/* Эти регистры принадлежат поставщикам. Здесь только контрольные чтения. */
	s->larb = devm_ioremap(dev, 0x1a001000, SZ_4K);
	s->cg = devm_ioremap(dev, 0x1a000000, SZ_4K);
	s->spm = devm_ioremap(dev, 0x10006000, SZ_4K);
	s->top = devm_ioremap(dev, 0x10000000, SZ_4K);
	if (!s->larb || !s->cg || !s->spm || !s->top)
		return -ENOMEM;
	s->clk = devm_clk_get(dev, "rx");
	if (IS_ERR(s->clk))
		return PTR_ERR(s->clk);
	s->cam = dev_pm_domain_attach_by_name(dev, "cam");
	if (IS_ERR_OR_NULL(s->cam))
		return s->cam ? PTR_ERR(s->cam) : -ENODEV;
	s->csi = dev_pm_domain_attach_by_name(dev, "csi");
	if (IS_ERR_OR_NULL(s->csi)) {
		ret = s->csi ? PTR_ERR(s->csi) : -ENODEV;
		goto detach;
	}
	pm_runtime_enable(dev);
	ret = pm_runtime_resume_and_get(s->cam);
	if (ret < 0)
		goto disable;
	ret = pm_runtime_resume_and_get(s->csi);
	if (ret < 0)
		goto put_cam;
	ret = pm_runtime_resume_and_get(dev);
	if (ret < 0)
		goto put_csi;
	ret = clk_prepare_enable(s->clk);
	if (!ret) {
		dev_info(dev, "runtime on rx=%lu\n", clk_get_rate(s->clk));
		ret = trial(s);
		if (s->pinned)
			return ret;
		clk_disable_unprepare(s->clk);
	}
	err = pm_runtime_put_sync_suspend(dev);
	if (!ret && err < 0)
		ret = err;
put_csi:
	pm_runtime_put_sync_suspend(s->csi);
put_cam:
	pm_runtime_put_sync_suspend(s->cam);
disable:
	pm_runtime_disable(dev);
	dev_pm_domain_detach(s->csi, true);
detach:
	dev_pm_domain_detach(s->cam, true);
	return ret;
}

static int probe(struct platform_device *pdev)
{
	if (capture_dev)
		return -EBUSY;
	capture_dev = pdev;
	return 0;
}
static const struct of_device_id match[] = {
	{ .compatible = "xiaomi,miel-camsv-test" }, {}
};
static struct platform_driver test_driver = {
	.probe = probe,
	.driver = { .name = MIEL_NAME, .of_match_table = match,
		    .suppress_bind_attrs = true },
};
/* Привязка драйвера только на время сеанса сериализует доступ к CAMSV4. */
static int capture_thread(void *unused)
{
	struct board b = {};
	struct device_node *old;
	int ret;

	capture_dev = NULL;
	ret = platform_driver_register(&test_driver);
	if (ret)
		goto done;
	if (!capture_dev) {
		ret = -EBUSY;
		goto unregister;
	}
	old = of_find_node_by_path("/" NODE_NAME);
	if (old) {
		of_node_put(old);
		ret = -EBUSY;
		goto unregister;
	}
	ret = setup(&b);
	if (!ret)
		ret = ready(&b);
	if (!ret && !READ_ONCE(closing))
		ret = with_bus(&b);
	finish(&b);
unregister:
	if (!broken)
		platform_driver_unregister(&test_driver);
done:
	pr_info("closed frames=%u result=%d\n", meta.sequence, ret);
	WRITE_ONCE(stream_error, ret ?: -EPIPE);
	complete(&reply);
	kthread_complete_and_exit(&ended, 0);
}

static int cam_open(struct inode *inode, struct file *file)
{
	if (atomic_cmpxchg(&busy, 0, 1))
		return -EBUSY;
	if (broken) {
		atomic_set(&busy, 0);
		return -EIO;
	}
	out = vzalloc(FRAME);
	if (!out) {
		atomic_set(&busy, 0);
		return -ENOMEM;
	}
	reinit_completion(&kick);
	complete(&kick);
	reinit_completion(&reply);
	reinit_completion(&ended);
	started = closing = false;
	stream_error = 0;
	meta = (struct metadata){ .lines = INPUT == REAR ? 3800 : 1790,
				  .gain = INPUT == REAR ? 64 : 128 };
	want = (struct controls){};
	return stream_open(inode, file);
}

static int cam_release(struct inode *inode, struct file *file)
{
	if (started) {
		WRITE_ONCE(closing, true);
		complete(&kick);
		wait_for_completion(&ended);
	}
	memzero_explicit(out, FRAME);
	vfree(out);
	out = NULL;
	atomic_set(&busy, 0);
	return 0;
}

static ssize_t cam_read(struct file *file, char __user *buf, size_t len, loff_t *unused)
{
	struct task_struct *task;
	ssize_t rc;

	if (len != FRAME + sizeof(info))
		return -EINVAL;
	if (mutex_lock_interruptible(&exchange))
		return -ERESTARTSYS;
	rc = READ_ONCE(stream_error);
	if (rc)
		goto finish;
	if (!started) {
		task = kthread_run(capture_thread, NULL, "miel-camera");
		if (IS_ERR(task)) {
			rc = PTR_ERR(task);
			goto finish;
		}
		started = true;
	}
	wait_for_completion(&reply);
	rc = READ_ONCE(stream_error);
	if (!rc) {
		rc = -EFAULT;
		if (!copy_to_user(buf, &info, sizeof(info)) &&
		    !copy_to_user(buf + sizeof(info), out, FRAME))
			rc = len;
		complete(&kick);
	}
finish:
	mutex_unlock(&exchange);
	return rc;
}

static ssize_t cam_write(struct file *file, const char __user *buf, size_t len, loff_t *unused)
{
	struct controls c;

	if (len != sizeof(c))
		return -EINVAL;
	if (copy_from_user(&c, buf, sizeof(c)))
		return -EFAULT;
	if (c.lines < 8 || c.lines > (INPUT == REAR ? 4770 : 1790) ||
	    c.gain < 32 || c.gain > (INPUT == REAR ? 960 : 448) ||
	    c.focus > (INPUT == REAR ? 1001 : 0))
		return -ERANGE;
	mutex_lock(&controls_lock);
	want = c;
	mutex_unlock(&controls_lock);
	return len;
}

static const struct file_operations camera_ops = {
	.owner = THIS_MODULE, .open = cam_open, .release = cam_release,
	.read = cam_read, .write = cam_write,
};
static struct miscdevice camera = {
	.minor = MISC_DYNAMIC_MINOR, .name = MIEL_NAME, .mode = 0600, .fops = &camera_ops
};
static int __init begin_camera(void)
{
	int rc;

	if (!of_machine_is_compatible("xiaomi,miel"))
		return -ENODEV;
	rc = register_pm_notifier(&vcm_pm);
	if (rc)
		return rc;
	rc = register_reboot_notifier(&vcm_reboot);
	if (!rc) {
		rc = platform_driver_register(&miel_rear_bus);
		if (!rc) {
			rc = misc_register(&camera);
			if (!rc)
				return 0;
			platform_driver_unregister(&miel_rear_bus);
		}
		unregister_reboot_notifier(&vcm_reboot);
	}
	unregister_pm_notifier(&vcm_pm);
	return rc;
}
static void __exit end_camera(void)
{
	misc_deregister(&camera);
	platform_driver_unregister(&miel_rear_bus);
	unregister_reboot_notifier(&vcm_reboot);
	unregister_pm_notifier(&vcm_pm);
}
module_init(begin_camera);
module_exit(end_camera);
MODULE_DESCRIPTION("Miel rear camera with monitored DW9800V autofocus");
MODULE_LICENSE("GPL");
