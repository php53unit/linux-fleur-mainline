#!/usr/bin/env python3
"""Проверка реальной последовательности CCCI с подменой SMC, MMIO и задержек."""
from pathlib import Path
import argparse
import subprocess
import tempfile

src = Path(__file__).with_name("fleur-md1-clock.c").read_text()
probe = src[src.index("static int clock_probe("):src.index("static int __init")]
model = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
typedef unsigned int u32;
#define BIT(n) (1U << (n))
enum { MD_REG_AP_MDSRC_REQ, MD_REG_AP_MDSRC_ACK, MD_REG_AP_MDSRC_SETTLE };
static u32 spm[0x438], infra[0x25c];
static int hold, fail, step, releases, delay, waits, settle, post;
static u32 initial, ack, end, after;
static u32 readl(u32 *p) {return *p;}
static u32 sample(const char *phase) {
    if (!strcmp(phase, "before")) return initial;
    if (!strcmp(phase, "ack")) {assert(step==3);return ack;}
    if (!strcmp(phase, "end")) {assert(waits==1);return end;}
    assert(!strcmp(phase,"after") && releases==1 && post==1);
    return after;
}
static int clock_smc(int op, int value) {
    ++step;
    if (op==MD_REG_AP_MDSRC_REQ && !value) {
        assert(step==4 && !releases);
        ++releases;
        return fail>=4 ? -16 : 0;
    }
    if (step==1) assert(op==MD_REG_AP_MDSRC_REQ && value==1);
    else if (step==2) assert(op==MD_REG_AP_MDSRC_SETTLE && value==0);
    else assert(step==3 && op==MD_REG_AP_MDSRC_ACK && value==0 && delay);
    /* На телефоне REQ, SETTLE, ACK, REQ(0) вернули -16, 3, -16, -16. */
    if (fail==6) return step==2 ? 3 : -16;
    return fail==step || fail==5 ? -16 : step==2 ? settle : 0;
}
static void mdelay(int ms) {assert(!delay && ms>=1 && ms<10); delay=ms;}
static void msleep(int ms) {
    if (ms==20) {assert(releases==1);++post;}
    else {assert(ms==3000 && step==3 && !releases);++waits;}
}
"""
cases = r"""
static void run(int error, int expected, int released, int slept) {
    step=releases=delay=waits=post=0;
    fail=error;
    assert(clock_probe()==expected);
    assert(releases==released && post==released && waits==slept);
    if (!released) assert(!step);
}
int main(void) {
    run(0,0,0,0);
    hold=1; initial=1; run(0,-EBUSY,0,0);
    initial=0; run(0,-EAGAIN,0,0);
    spm[0x16c]=1; spm[0x300]=13; spm[0x398]=1;
    run(0,-EAGAIN,0,0);
    spm[0x398]=0;
    infra[0x94]=BIT(23); run(0,-EAGAIN,0,0); infra[0x94]=0;
    for (int i=0;i<=5;i++) run(i,-ETIMEDOUT,1,0);
    ack=1; run(0,-ETIMEDOUT,1,0);
    ack=16; run(0,-ETIMEDOUT,1,0);
    ack=17; run(0,-EIO,1,1);
    end=17;
    for (int i=0;i<=6;i++) run(i,0,1,1);
    assert(delay==3);
    after=1; run(0,-EBUSY,1,1); run(5,-EBUSY,1,1);
    after=0;
    for (settle=0;settle<=11;settle++) {
        run(0,0,1,1);
        assert(delay==((settle>0 && settle<10)?settle:3));
    }
    puts("CCCI clock request/release OK");
    return 0;
}
"""
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--arm64", type=Path, help="Также собрать статическую модель ARM64")
args = parser.parse_args()
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    (path / "test.c").write_text(model + probe + cases)
    flags = ["-std=gnu11", "-Wall", "-Werror", "-O2", str(path / "test.c"), "-o"]
    subprocess.run(["cc", *flags, path / "test"], check=True)
    subprocess.run([path / "test"], check=True)
    if args.arm64:
        subprocess.run(["aarch64-linux-gnu-gcc", "-static", *flags, args.arm64], check=True)
