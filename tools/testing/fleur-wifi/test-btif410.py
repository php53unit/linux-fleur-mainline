"""Проверка native-пути PIO на ПК с регистрами в памяти вместо MMIO."""
from pathlib import Path
import subprocess
import tempfile

lab = Path(__file__).resolve().parent
test = r"""
#include <stdint.h>
#include <errno.h>
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include <assert.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define __iomem
#define CONN405_INFRA 1
#define BIT(i) (1U << (i))
#define GENMASK(hi,lo) ((BIT((hi)+1)-1) & ~(BIT(lo)-1))
#define SZ_4K 4096
#define msecs_to_jiffies(t) (t)
#define time_before(a,b) ((long)((a)-(b)) < 0)
static unsigned long jiffies;
#define udelay(t) (++jiffies)
#define usleep_range(a,b) (++jiffies)
struct platform_device { int dev; };
struct device_node { int active; };
struct resource { u32 start, size; };
static struct device_node node;
static struct platform_device pdev;
static u8 mmio[SZ_4K];
static u32 regs[64], clock0, gate_writes, writes, nbytes;
static bool busy, bad_clock, bound, available;
static u32 test_port = 0x1100c000;
#define of_find_node_by_path(n) (&node)
#define of_find_device_by_node(n) (bound ? &pdev : NULL)
#define of_device_is_available(n) available
#define of_device_is_compatible(n,k) true
#define of_address_to_resource(n,i,r) (((r)->start = test_port), ((r)->size = SZ_4K),0)
#define resource_size(r) ((r)->size)
#define request_mem_region(s,n,d) (!busy)
#define ioremap(s,n) mmio
#define release_mem_region(s,n) ((void)0)
#define put_device(d) ((void)0)
#define of_node_put(n) ((void)0)
static u32 readl(void *addr)
{
    size_t offset = (u8 *)addr - mmio;
    assert(offset % 4 == 0 && offset < sizeof(regs));
    return regs[offset / 4];
}
static void writel(u32 value, void *addr)
{
    size_t offset = (u8 *)addr - mmio;
    assert(offset == 0xc || offset == 0x6c || offset == 0x60 || offset == 0x4c);
    assert(!(clock0 & BIT(31)));
    if (offset == 0x4c)
        assert(value == 4);
    writes++;
    regs[offset / 4] = value;
}
static u8 readb(void *addr)
{
    assert(addr == mmio && (regs[5] & 1));
    return nbytes++;
}
static void writeb(u8 v, void *addr)
{
    assert(addr == mmio && v == nbytes++);
}
static int rd(void *ctx, int area, unsigned off, u32 *v)
{
    assert(!ctx && area == CONN405_INFRA && off == 0x90);
    *v = clock0;
    return 0;
}
static int wr(void *ctx, int area, unsigned off, u32 v)
{
    assert(!ctx && area == CONN405_INFRA && off == 0x84 && v == BIT(31));
    gate_writes++;
    if (!bad_clock)
        clock0 &= ~v;
    return 0;
}
struct conn_hw {
    void *ctx;
    int (*rd_reg)(void *, int, unsigned, u32 *);
    int (*wr_reg)(void *, int, unsigned, u32);
};
#include "btif410.inc"
int main(void)
{
    struct conn_hw hw = {NULL, rd, wr};
    u8 tx[17], rx[3];
    for (unsigned i = 0; i < sizeof(tx); i++)
        tx[i] = i;
    bound = true;
    assert(btif_open410(&hw) == -ENODEV);
    bound = false;
    available = true;
    assert(btif_open410(&hw) == -ENODEV);
    available = false;
    test_port++;
    assert(btif_open410(&hw) == -ENODEV);
    test_port--;
    busy = true;
    assert(btif_open410(&hw) == -EBUSY);
    busy = false;
    assert(!writes && !gate_writes);
    clock0 = BIT(31) | 7;
    bad_clock = true;
    assert(btif_open410(&hw) == -EIO && !writes && gate_writes == 1);
    bad_clock = false;
    for (int i = 0; i < 5; i++) {
        fifo410 = NULL;
        memset(regs, 0, sizeof(regs));
        regs[5] = BIT(6);
        if (i == 0) regs[1] = 1;
        if (i == 1) regs[0x4c/4] = 3;
        if (i == 2) regs[5] |= 1;
        if (i == 3) regs[5] = 0;
        if (i == 4) regs[0x48/4] = 1;
        assert(btif_open410(&hw) == -EBUSY && !writes);
    }
    fifo410 = NULL;
    regs[0x48/4] = 0;
    assert(!btif_open410(&hw) && clock0 == 7 && writes == 4 && gate_writes == 2);
    assert(btif_open410(&hw) == -EBUSY);
    assert(btif_tx410(tx, 17) == -EMSGSIZE && !nbytes);
    assert(!btif_tx410(tx, 16) && nbytes == 16);
    assert(btif_rx410(rx, 1, jiffies + 100) == -ETIMEDOUT);
    regs[5] = 1;
    assert(!btif_rx410(rx, 3, jiffies + 100) && rx[2] == 18);
    assert(btif_tx410(tx, 1) == -ETIMEDOUT);
    regs[5] = ~0U;
    assert(btif_tx410(tx, 1) == -EIO);
    puts("V410_PIO_OK owner=checked gate=checked busy=5 tx=16 rx=3 timeout=2");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "linux").mkdir()
    for header in ("io.h", "ioport.h", "of_platform.h"):
        (path / "linux" / header).touch()
    prog = path / "pio"
    subprocess.run(["cc", "-I", tmp, "-I", str(lab), "-Wall", "-Wextra", "-Werror", "-O2",
                    "-x", "c", "-", "-o", str(prog)], text=True, input=test, check=True)
    subprocess.run([prog], check=True, timeout=3)
