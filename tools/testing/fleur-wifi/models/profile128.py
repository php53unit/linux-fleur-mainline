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
