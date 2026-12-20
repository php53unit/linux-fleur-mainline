"""Изолированное извлечение расчётов SysTracker без доступа к MMIO."""
import hashlib,re,sys
from pathlib import Path
root=Path(sys.argv[1])/"drivers/misc/mediatek/systracker"
def read(name,digest):
    b=(root/name).read_bytes()
    if hashlib.sha256(b).hexdigest()!=digest:
        raise SystemExit(name)
    return b.decode()
c=read("systracker_interface_v2.c","4cf880cc54865de58a13be2a9d43c796fc497d5d2c2c94dbf915141994dfbb53")
h=read("systracker_v2.h","5b76c89bfd1cd62177bb7cc66c2ebfaaf17f36d51356cb39d75b8a9942035c1b")
print(h[h.index("#if defined(CONFIG_MACH_MT6758)"):h.index("#define BUS_DBG_MAX_TIMEOUT_VAL")])
for name in ("unsigned int systracker_timeout_value_default","unsigned int systracker_timeout2_value_default","void systracker_enable_default"):
    a=c.index(name+"(void)")
    s=c[a:c.index("\n}",a)+2]
    s=s.replace("track_config.","config128.").replace("writel(","write128(")
    s=s.replace("systracker_timeout_value()","systracker_timeout_value_default()")
    s=s.replace("systracker_timeout2_value()","systracker_timeout2_value_default()")
    for i,r in enumerate(("BUS_DBG_TIMER_CON0","BUS_DBG_TIMER_CON1","BUS_DBG_CON_INFRA")):
        s=s.replace("IOMEM("+r+")",str(i))
    print("static "+s.replace("mb();",""))

# v152 использует те же проверенные исходники. Сверяем оба декодера AW.
aw_blocks = [part.split("entry_tid", 1)[0] for part in c.split("reg_value           = track_entry.aw_track_h[i];")[1:]]
for field in ("valid", "secure", "id"):
    pattern = rf"entry_{field}\s*=\s*extract_n2mbits\(reg_value, (\d+), (\d+)\)"
    ranges = [pair for block in aw_blocks for pair in re.findall(pattern, block)]
    if len(set(ranges)) != 1 or len(ranges) != 2:
        raise SystemExit(field)
    lo, hi = ranges[0]
    print(f"#define AW152_{field.upper()}(x) (((x) & GENMASK({hi}, {lo})) >> {lo})")

# v153 воспроизводит порядок чтений save_entry без адресов устройства.
print(h[h.index("struct systracker_entry_t {"):h.index("struct systracker_config_t {")])
print("#define BUS_DBG_BASE 0")
print("#define BUS_DBG_INFRA_BASE 0x1000")
defs = [line for line in h.splitlines() if line.startswith("#define BUS_DBG_")
        and ("(BUS_DBG_BASE" in line or "(BUS_DBG_INFRA_BASE" in line)]
print(*defs, sep="\n")
# v159 оставляет только смещения для чтения синтетических снимков.
print("static const u32 offsets159[] = { BUS_DBG_TIMER_R0, BUS_DBG_TIMER_R1, BUS_DBG_MON };")
start = c.index("void save_entry(void)")
body = c[c.index("{", start):c.index("\n}", start)+2]
print("static void save153(struct systracker_entry_t *entry, u32 (*sample)(u32))")
print(re.sub(r"readl\(IOMEM\((.*?)\)\);", r"sample(\1);", body.replace("track_entry.", "entry->")))
# ARM64 обходит больше индексов, чем общий код. Проверяем пересечение смещений.
platform = read("mt6785/systracker_platform.c", "e7de1e8d286efbd3f6955d653e8394b8decf415de382667dc3039bd48fb90c4c")
if "for (i = 0; i < 32; i++)" not in platform.split("AW_TRACKER Timeout Entry")[0].split("IRQ_AW_STA1")[-1]:
    raise SystemExit("ARM64 AW")
print("static_assert(BUS_DBG_NUM_TRACKER == 8);")
print("static_assert(BUS_DBG_AW_TRACK_L(16) == BUS_DBG_AW_TRANS_TID(0));")
print("static_assert(BUS_DBG_AW_TRACK_L(27) == BUS_DBG_W_TRACK_DATA6);")
print("static_assert(BUS_DBG_AW_TRACK_H(27) == BUS_DBG_W_TRACK_DATA7);")
for line in defs:
    print("#undef", line.split()[1].split("(")[0])
print("#undef BUS_DBG_BASE\n#undef BUS_DBG_INFRA_BASE")

# v155 сохраняет три отдельных чтения управляющего регистра.
start = c.index("void systracker_reset_default(void)")
body = c[c.index("{", start):c.index("\n}", start)+2]
body = body.replace("readl(IOMEM(BUS_DBG_CON))", "get()")
body = body.replace("writel(", "put(").replace(", IOMEM(BUS_DBG_CON)", "")
print("static void reset155(u32 (*get)(void), void (*put)(u32))")
print(body.replace("mb();", ""))
