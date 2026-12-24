#!/usr/bin/env python3
"""Проверка последовательности домена MD1 на модели регистров."""
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[3]
source = (root / "drivers/net/wwan/fleur_ccci/fleur-md1-domain.c").read_text()
body = source[source.index("int fleur_md1_domain_state("):]
prefix = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#define BIT(n) (1U << (n))
#define pr_err_ratelimited(...) ((void)0)
#define MD1_POLL_US 10
#define MD1_TIMEOUT_US 1000000
#define MD1_PWR_ON BIT(2)
#define MD1_RST_B BIT(0)
#define MD1_PROTECT0 (BIT(7) | BIT(3) | BIT(4))
#define MD1_PROTECT1 BIT(6)
struct regmap { unsigned int regs[256]; bool infra, stuck; };
struct fleur_md1_domain { struct regmap *spm, *infra; bool faulted; };
static int calls, fail_at, writes;
static int regmap_read(struct regmap *r, unsigned int off, unsigned int *v)
{
    if (++calls == fail_at) return -EIO;
    *v = r->regs[off / 4];
    return 0;
}
static int regmap_write(struct regmap *r, unsigned int off, unsigned int v)
{
    if (++calls == fail_at) return -EIO;
    writes++;
    if (r->infra) {
        if (off == 0x2a0) r->regs[0x228 / 4] |= v;
        else if (off == 0x2a4) r->regs[0x228 / 4] &= ~v;
        else if (off == 0x2a8) r->regs[0x258 / 4] |= v;
        else if (off == 0x2ac) r->regs[0x258 / 4] &= ~v;
        else assert(0);
    } else {
        r->regs[off / 4] = v;
        if (off == 0x300 && !r->stuck)
            r->regs[0x16c / 4] = !!(v & MD1_PWR_ON);
    }
    return 0;
}
static int regmap_set_bits(struct regmap *r, unsigned int off, unsigned int bits)
{ return regmap_write(r, off, r->regs[off / 4] | bits); }
static int regmap_clear_bits(struct regmap *r, unsigned int off, unsigned int bits)
{ return regmap_write(r, off, r->regs[off / 4] & ~bits); }
#define regmap_read_poll_timeout(r, off, v, cond, delay, timeout) \
    ({ int e = regmap_read(r, off, &(v)); e ? e : ((cond) ? 0 : -ETIMEDOUT); })
"""
suffix = r"""
static void init_on(struct regmap *s, struct regmap *i)
{
    memset(s, 0, sizeof(*s)); memset(i, 0, sizeof(*i));
    i->infra = true;
    s->regs[0x16c / 4] = 1;
    s->regs[0x300 / 4] = MD1_PWR_ON | MD1_RST_B | BIT(3);
    s->regs[0x398 / 4] = BIT(7);
    i->regs[0x228 / 4] = BIT(20);
    i->regs[0x258 / 4] = BIT(21);
}
int main(void)
{
    struct regmap s, i;
    struct fleur_md1_domain d = {&s, &i, false};
    int n, total;
    init_on(&s, &i);
    assert(fleur_md1_domain_state(&d) == 1);
    s.regs[0x16c / 4] = 0;
    assert(fleur_md1_domain_state(&d) == -EUCLEAN);
    s.regs[0x16c / 4] = 1;
    calls = writes = 0;
    assert(!fleur_md1_domain_off(&d));
    assert(fleur_md1_domain_state(&d) == 0);
    assert(s.regs[0x398 / 4] == (BIT(7) | 3));
    assert(!fleur_md1_domain_on(&d));
    assert(fleur_md1_domain_state(&d) == 1);
    assert(s.regs[0x398 / 4] == BIT(7));
    assert(i.regs[0x228 / 4] == BIT(20));
    assert(i.regs[0x258 / 4] == BIT(21));
    init_on(&s, &i); d.faulted = false; calls = 0;
    assert(!fleur_md1_domain_off(&d));
    assert(!fleur_md1_domain_on(&d));
    total = calls;
    for (n = 1; n <= total; n++) {
        init_on(&s, &i); d.faulted = false; calls = writes = 0; fail_at = n;
        int ret = fleur_md1_domain_off(&d);
        if (!ret) ret = fleur_md1_domain_on(&d);
        assert(ret < 0);
        if (d.faulted) {
            int old = calls;
            assert(fleur_md1_domain_on(&d) < 0 && calls == old);
        }
    }
    fail_at = 0; init_on(&s, &i); d.faulted = false;
    s.stuck = true;
    assert(fleur_md1_domain_off(&d) == -ETIMEDOUT && d.faulted);
    puts("Модель домена MD1 пройдена");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(prefix + body + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Werror",
                    str(path / "test.c"), "-o", str(path / "test")], check=True)
    subprocess.run([str(path / "test")], check=True)
