#!/usr/bin/env python3
"""Собрать реальные функции AUXADC и RPC с моделью MMIO для ПК или ARM64."""
from pathlib import Path
import subprocess
import sys
import tempfile

d = Path(__file__).resolve().parents[3] / "drivers/net/wwan/fleur_ccci"
adc = (d / "ccci_auxadc.c").read_text()
rpc = (d / "port_rpc.c").read_text()
wire = (d / "vendor/src/port/port_rpc.h").read_text()

prefix = r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
typedef uint16_t u16;
typedef uint8_t u8;
#define __iomem
#define __packed __attribute__((packed))
#define BIT(n) (1U << (n))
#define check_mul_overflow __builtin_mul_overflow
#define pr_info_ratelimited(...) ((void)0)
struct regmap { u32 status; };
static u32 mmio[64];
static int fault, reads, triggers, gpio_calls;
static u32 readl(void *p) { reads++; return *(u32 *)p; }
static void writel(u32 value, void *p) {
    unsigned off = (char *)p - (char *)mmio;
    if (off == ADC_MISC) {
        assert(!((value ^ mmio[off/4]) & ~ADC_PWR));
        if (fault != 4) mmio[off/4] = value;
        return;
    }
    assert(value == BIT(2) && (mmio[ADC_MISC/4] & ADC_PWR));
    if (off == ADC_CLR) {
        mmio[ADC_CON1/4] &= ~value;
        if (fault != 1) mmio[ADC_DAT2/4] &= ~ADC_RDY;
    } else {
        assert(off == ADC_SET);
        mmio[ADC_CON1/4] |= value;
        triggers++;
        if (fault != 2) mmio[ADC_DAT2/4] = ADC_RDY | 2048;
    }
}
static int regmap_read(struct regmap *m, u32 r, u32 *v) {
    assert(r == INFRA_STA);
    *v = m->status;
    return 0;
}
static int regmap_write(struct regmap *m, u32 r, u32 v) {
    assert(v == BIT(10));
    if (r == INFRA_CLR) {
        if (fault != 3) m->status &= ~v;
    } else {
        assert(r == INFRA_SET);
        if (fault != 5) m->status |= v;
    }
    return 0;
}
#define usleep_range(a,b) assert((a)>=1000)
#define udelay(t) assert((t)>=25)
#define readl_poll_timeout(p,v,c,t,l) ({ (v)=readl(p); (c)?0:-ETIMEDOUT; })
#define regmap_read_poll_timeout(m,r,v,c,t,l) ({ regmap_read(m,r,&(v)); (c)?0:-ETIMEDOUT; })
static int get_md_gpio_info(char *name, int len, void *num) {
    gpio_calls++; *(u32 *)num = 41; return 1;
}
static int get_md_gpio_val(unsigned n) {return n;}
"""
test = r"""
int main(void) {
    const u32 bad = 0x0f0f0f0f, trim = BIT(20) | (540U << 10) | 520U;
    struct ccci_rpc_gpio_adc_intput_v2 in = { .reqMask=0x30, .adcChMeasCount=3 };
    struct ccci_rpc_gpio_adc_output_v2 out;
    _Static_assert(sizeof(in)==425 && sizeof(out)==88, "v2 size");
    _Static_assert(offsetof(typeof(out),adcChNum)==80 && offsetof(typeof(out),adcChMeasSum)==84, "v2 offset");
    memset(&out, 15, sizeof(out));
    ccci_rpc_get_gpio_adc_v2(&in,&out);
    assert(out.adcChNum==bad && out.adcChMeasSum==bad);
    assert(adc_voltage(0,0)==0 && adc_voltage(4095,0)==1499);
    assert(adc_voltage(2048,0)==750 && adc_voltage(2048,trim)==741);
    assert(adc_voltage(0,BIT(20)|513)==-ERANGE);
    assert(adc_voltage(4095,BIT(20))==-ERANGE);
    int cases = 0;
    for (int i=0;i<8;i++) for (fault=0;fault<=5;fault++) {
        u32 old_gate = BIT(23) | ((i & 1)? INFRA_ADC:0);
        u32 old_misc = BIT(6) | ((i & 2)? ADC_PWR:0);
        u32 old_con = BIT(7) | ((i & 4)? BIT(2):0);
        struct regmap m = { old_gate };
        mmio[ADC_CON1/4]=old_con;
        mmio[ADC_MISC/4]=old_misc;
        mmio[ADC_DAT2/4]=ADC_RDY | 123;
        reads=triggers=0;
        int v=adc_clocked(&m,mmio,trim);
        if (fault==1 || fault==2 || (fault==3 && (i&1))) assert(v==-ETIMEDOUT);
        else if ((fault==4 && !(i&2)) || (fault==5 && (i&1))) assert(v==-EIO);
        else assert(v==741 && triggers==1);
        if (fault==3 && (i&1)) assert(!reads);
        if (fault==1 && !(i&4)) assert(!triggers);
        if (fault!=5) assert(m.status==old_gate);
        assert(mmio[ADC_MISC/4]==old_misc && mmio[ADC_CON1/4]==old_con);
        cases++;
    }
    mmio[ADC_DAT2/4]=0;
    assert(adc_sample(mmio,trim)==-EBUSY);
    mmio[ADC_MISC/4]=0;
    mmio[ADC_CON2/4]=BIT(0);
    assert(adc_sample(mmio,trim)==-EBUSY);
    mmio[ADC_CON2/4]=0;
    mmio[ADC_CON0/4]=BIT(2);
    assert(adc_sample(mmio,trim)==-EBUSY);
    mmio[ADC_CON0/4]=0;
    assert(adc_sample(mmio,trim)==741);
    assert(mmio[ADC_CON1/4]==(BIT(7)|BIT(2)) && !mmio[ADC_MISC/4]);
    adc_mv=741;
    memset(in.adcChName,'a',sizeof(in.adcChName));
    ccci_rpc_get_gpio_adc_v2(&in,&out);
    assert(out.adcChNum==2 && out.adcChMeasSum==2223 && out.gpioPinValue[0]==bad);
    for (int i=0;i<3;i++) {
        in.adcChMeasCount = i==0 ? 0 : i==1 ? UINT32_MAX : 1;
        if (i==2) { in.reqMask=0x20; in.adcChNum=7; }
        memset(&out,15,sizeof(out));
        ccci_rpc_get_gpio_adc_v2(&in,&out);
        assert(out.adcChNum==bad && out.adcChMeasSum==bad);
    }
    in.adcChNum=2;
    ccci_rpc_get_gpio_adc_v2(&in,&out);
    assert(out.adcChNum==bad && out.adcChMeasSum==741);
    memset(&out,15,sizeof(out));
    in.reqMask=3;
    in.gpioValidPinMask=1;
    ccci_rpc_get_gpio_adc_v2(&in,&out);
    assert(gpio_calls==1 && out.gpioPinNum[0]==41 && out.gpioPinValue[0]==1);
    assert(out.adcChNum==bad && out.adcChMeasSum==bad);
    struct ccci_rpc_gpio_adc_intput a={.reqMask=0x10};
    struct ccci_rpc_gpio_adc_output b;
    memset(&b,15,sizeof(b));
    ccci_rpc_get_gpio_adc(&a,&b);
    assert(b.adcChNum==2 && b.adcChMeasSum==bad);
    a.reqMask=0x30; a.adcChMeasCount=2;
    ccci_rpc_get_gpio_adc(&a,&b);
    assert(b.adcChNum==2 && b.adcChMeasSum==1482);
    printf("FLEUR_AUXADC_OK mmio=%d rpc=v1,v2 gpio=ok\n",cases);
    return 0;
}
"""
source = (prefix[:prefix.index("struct regmap")] +
          adc[adc.index("#define MD_CHANNEL"):adc.index("static int adc_mv")] +
          prefix[prefix.index("struct regmap"):] +
          adc[adc.index("static int adc_mv"):adc.index("static bool adc_prop")] +
          wire[wire.index("#ifdef CONFIG_MTK_TC1_FEATURE", wire.index("struct ccci_rpc_queue_mapping")):
               wire.index("struct ccci_rpc_dsp_emi_mpu_input")] +
          rpc[rpc.index("struct md_adc_reply"):rpc.index("static int ccci_rpc_remap_queue")] + test)
if sys.argv[1:] == ["--emit-c"]:
    print(source)
else:
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "check"
        subprocess.run(["cc", "-Wall", "-Werror", "-x", "c", "-", "-o", binary],
                       input=source, text=True, check=True)
        subprocess.run([binary], check=True)
