"""Сверка источников о CONN, защите шины и CCIF4 для v382. Только локальные файлы."""
from hashlib import sha256
from pathlib import Path
from struct import pack, unpack, unpack_from
import re
import sys
import tarfile

from lk355 import require

xiaomi, archive, lk_path, pre_path = map(Path, sys.argv[1:5])

pg_path = xiaomi / "drivers/clk/mediatek/clk-mt6781-pg.c"
clk_path = xiaomi / "drivers/clk/mediatek/clk-mt6781.c"
ids_path = xiaomi / "include/dt-bindings/clock/mt6781-clk.h"
for path, digest in ((pg_path, "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2"),
                     (clk_path, "a8ae5b269f176a9e41926b9258a6b610b7a3919d8652a569bdba3eac98a47f21"),
                     (ids_path, "524366a9ee2ee11944d05b9b987e1da9db466631f8af779a7e21d957b4957251")):
    require(sha256(path.read_bytes()).hexdigest() == digest, path.name)

# Штатная последовательность Xiaomi: порядок SET/CLR и ожидания только своего бита.
pg = pg_path.read_text(encoding="utf-8")
bits = dict(re.findall(r"^#define (\w+)\s+\(+0x1 << (\d+)\)+", pg, re.M))
for step, bit in ((1, 18), (2, 14), (3, 13), (4, 16)):
    name = f"CONN_PROT_STEP{step}_0_MASK"
    require(int(bits[name]) == bit and bits[name.replace("_MASK", "_ACK_MASK")] == bits[name], name)
start = pg.index("int spm_mtcmos_ctrl_conn(int state)\n{")
body = pg[start:pg.index("\n}", start)]
ops = re.findall(r"spm_write\((INFRA_TOPAXI_PROTECTEN(?:_1)?_(?:SET|CLR)), (\w+)\);", body)
expected = [
    ("INFRA_TOPAXI_PROTECTEN_1_SET", "CONN_PROT_STEP1_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_SET", "CONN_PROT_STEP2_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_SET", "CONN_PROT_STEP3_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_SET", "CONN_PROT_STEP4_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_CLR", "CONN_PROT_STEP4_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_CLR", "CONN_PROT_STEP3_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_CLR", "CONN_PROT_STEP2_0_MASK"),
    ("INFRA_TOPAXI_PROTECTEN_1_CLR", "CONN_PROT_STEP1_0_MASK"),
]
require(ops == expected, "CONN protect order")
waits = re.findall(r"while \(\(spm_read\((INFRA_TOPAXI_PROTECTEN_STA1(?:_1)?)\) & "
                   r"(CONN_PROT_STEP(\d)_0_ACK_MASK)\)\s*!=\s*\2\)", body)
require([(sta, name, step) for sta, name, step in waits] ==
        [("INFRA_TOPAXI_PROTECTEN_STA1_1", "CONN_PROT_STEP1_0_ACK_MASK", "1"),
         ("INFRA_TOPAXI_PROTECTEN_STA1", "CONN_PROT_STEP2_0_ACK_MASK", "2"),
         ("INFRA_TOPAXI_PROTECTEN_STA1", "CONN_PROT_STEP3_0_ACK_MASK", "3"),
         ("INFRA_TOPAXI_PROTECTEN_STA1", "CONN_PROT_STEP4_0_ACK_MASK", "4")], "ACK waits")
# Снятие защиты синхронизировано комментариями об игнорировании ACK.
require(body.count("after releasing protect has been ignored") == 4, "clear ACK ignored")
flat = " ".join(body.split())
pos = 0
for marker in ("Start to turn off CONN", "Finish to turn off CONN",
               "Start to turn on CONN", "Finish to turn on CONN"):
    pos = flat.index(marker, pos) + len(marker)


def dis_mask(name):
    match = re.search(r"^#define " + name + r"\s+(.*?)(?=\n#define |\n\n)", pg, re.M | re.S)
    require(match, name)
    return sum(1 << int(bit) for bit in re.findall(r"\(0x1 << (\d+)\)", match.group(1)))


require(dis_mask("DIS_PROT_STEP1_0_MASK") == 0x1800 and dis_mask("DIS_PROT_STEP2_0_MASK") == 0xc06,
        "DIS masks")

# В Xiaomi clk-mt6781.c CCIF4 AP — гейт с регистрами 0xc0/0xc4/0xc8 и битом 24.
clk = " ".join(clk_path.read_text(encoding="utf-8").split())
require("static const struct mtk_gate_regs infra3_cg_regs = { .set_ofs = 0xc0, .clr_ofs = 0xc4, "
        ".sta_ofs = 0xc8, };" in clk, "infra3_cg_regs")
require(re.search(r"GATE_INFRA3\(INFRACFG_AO_CCIF4_AP_CG, \"infra_ccif4_ap\", \"axi_sel\", 24\)", clk),
        "CCIF4 gate")
require(re.search(r"#define GATE_INFRA3\(_id, _name, _parent, _shift\) \{.*?"
                  r"\.ops = &mtk_clk_gate_ops_setclr,", clk), "gate ops")
# Вендорская таблица ID: 102 = CCIF4 AP. Именно этот ID стоит в DT LK.
require(re.search(r"^#define INFRACFG_AO_CCIF4_AP_CG\s+102\s*$",
                 ids_path.read_text(encoding="utf-8"), re.M), "CCIF4 id")

# В основном ядре setclr означает "enable = сброс бита гейта", т.е. 0 в STA открывает часы.
root = Path(__file__).resolve().parents[3]
gate = (root / "drivers/clk/mediatek/clk-gate.c").read_text(encoding="utf-8")
require(re.search(r"const struct clk_ops mtk_clk_gate_ops_setclr = \{\s*"
                  r"\.is_enabled\s*=\s*mtk_cg_bit_is_cleared,\s*"
                  r"\.enable\s*=\s*mtk_cg_enable,\s*"
                  r"\.disable\s*=\s*mtk_cg_disable,", gate) and
        re.search(r"static int mtk_cg_enable\(struct clk_hw \*hw\)\s*\{\s*mtk_cg_clr_bit\(hw\);", gate),
        "setclr semantics")

# Штатный драйвер WMT включает CCIF4 AP при старте CONNSYS и выключает при остановке.
require(sha256(archive.read_bytes()).hexdigest() ==
        "772cfe5dcb5af6e9aaf56aa391784e08091de583d7bb3bd2e4bd57f8d787c248", "mtk.tar.gz")
mt_root = ("MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/"
           "connectivity/common/common_main/platform/")
with tarfile.open(archive) as src:
    mt = src.extractfile(mt_root + "mt6781.c").read()
    hdr = src.extractfile(mt_root + "include/mt6781.h").read()
require(sha256(mt).hexdigest() == "4a849ac308a9b23bd909c421f10e94ec1841343fb4910b92bcb6468ff7a292e2",
        "mt6781.c")
require(sha256(hdr).hexdigest() == "141795031fd0a79ba1408a01735bf3b48496bbb5f9a20ec7f6585650c5c307dc",
        "mt6781.h")
mt_text = " ".join(mt.decode("utf-8").split())
start = mt_text.index("static INT32 consys_hw_power_ctrl(MTK_WCN_BOOL enable) {")
end = mt_text.index("static INT32 consys_ahb_clock_ctrl", start)
body = mt_text[start:end]
pos = 0
for marker in ("clk_prepare_enable(clk_infracfg_ao_ccif4_ap_cg);",
               "clk_prepare_enable(clk_scp_conn_main);",
               "clk_disable_unprepare(clk_scp_conn_main);",
               "udelay(100);",
               "INFRASYS_COMMON_AP2MD_PCCIF4_AP_PCCIF_ACK_OFFSET), 0xFF);",
               "clk_disable_unprepare(clk_infracfg_ao_ccif4_ap_cg);"):
    pos = body.index(marker, pos) + len(marker)
hdr_text = " ".join(hdr.decode("utf-8").split())
require("INFRASYS_COMMON_AP2MD_PCCIF4_AP_PERI_AP_CCU_CONFIG (0xC14)" in hdr_text and
        "INFRASYS_COMMON_AP2MD_PCCIF4_AP_PCCIF_ACK_OFFSET (0x14)" in hdr_text, "PCCIF4 header")

# Сверка с mainline: у MT8186 те же четыре шага CONN, но снятие защиты не ждёт ACK.
infra = (root / "include/linux/soc/mediatek/infracfg.h").read_text(encoding="utf-8")
for name, bit in (("MT8186_TOP_AXI_PROT_EN_1_CONN_ON_STEP1", 18),
                  ("MT8186_TOP_AXI_PROT_EN_CONN_ON_STEP2", 14),
                  ("MT8186_TOP_AXI_PROT_EN_CONN_ON_STEP3", 13),
                  ("MT8186_TOP_AXI_PROT_EN_CONN_ON_STEP4", 16)):
    require(re.search(r"^#define " + name + r"\s+\(BIT\(" + str(bit) + r"\)\)\s*$", infra, re.M), name)
dom = " ".join((root / "drivers/pmdomain/mediatek/mt8186-pm-domains.h").read_text(
    encoding="utf-8").split())
require(".ctl_offs = 0x304, .pwr_sta_offs = 0x16C, .pwr_sta2nd_offs = 0x170," in dom,
        "MT8186 CONN")
for step, bank in ((1, "_1"), (2, ""), (3, ""), (4, "")):
    require(f"BUS_PROT_WR_IGN(INFRA, MT8186_TOP_AXI_PROT_EN{bank}_CONN_ON_STEP{step}, "
            f"MT8186_TOP_AXI_PROT_EN{bank}_SET, MT8186_TOP_AXI_PROT_EN{bank}_CLR, "
            f"MT8186_TOP_AXI_PROT_EN{bank}_STA)," in dom, f"MT8186 step {step}")
pm = " ".join((root / "drivers/pmdomain/mediatek/mtk-pm-domains.h").read_text(
    encoding="utf-8").split())
require("BUS_PROT_COMPONENT_##_hwip | BUS_PROT_IGNORE_CLR_ACK" in pm, "IGNORE_CLR_ACK")

# DTB внутри LK: bring-up перечисляет CCIF4 AP (102), но не домен CONN (scpsys 2).
lk = lk_path.read_bytes()
require(sha256(lk).hexdigest() == "8b47be586ce3711e4082a54970674b65cda748690ca72d67fe0b9868c35d8dcc",
        "lk.img")
magics = [i for i in range(len(lk)) if lk.startswith(b"\xd0\x0d\xfe\xed", i)]
require(magics == [0x174660], "LK DTB offset")
fdt = lk[magics[0]:magics[0] + unpack_from(">I", lk, magics[0] + 4)[0]]
magic, totalsize, off_struct, off_strings, off_rsv, version, last_comp, boot_cpu, \
    size_strings, size_struct = unpack_from(">10I", fdt, 0)
require(magic == 0xd00dfeed and totalsize == len(fdt), "FDT header")


def fdt_string(off):
    end = fdt.index(b"\0", off_strings + off)
    return fdt[off_strings + off:end].decode("ascii")


nodes = {}
stack = []
pos = off_struct
while pos < off_struct + size_struct:
    token = unpack(">I", fdt[pos:pos + 4])[0]
    pos += 4
    if token == 1:
        end = fdt.index(b"\0", pos)
        name = fdt[pos:end].decode("ascii")
        pos = (end + 4) & ~3
        path = "/" + name if not stack else stack[-1].rstrip("/") + "/" + name
        stack.append(path)
        nodes[path] = {}
    elif token == 2:
        stack.pop()
    elif token == 3:
        length, name_off = unpack_from(">II", fdt, pos)
        pos += 8
        value = fdt[pos:pos + length]
        pos = (pos + length + 3) & ~3
        nodes[stack[-1]][fdt_string(name_off)] = value
    elif token == 4:
        continue
    elif token == 9:
        break
    else:
        require(False, f"FDT token {token}")

by_phandle = {}
clock_cells = {}
for path, props in nodes.items():
    ph = props.get("phandle", props.get("linux,phandle"))
    if ph:
        number = unpack(">I", ph)[0]
        by_phandle[number] = path
        if "#clock-cells" in props:
            clock_cells[path] = unpack(">I", props["#clock-cells"])[0]


def clocks(path):
    data = nodes[path]["clocks"]
    values = list(unpack(">%dI" % (len(data) // 4), data))
    result = []
    pos = 0
    while pos < len(values):
        number = values[pos]
        pos += 1
        provider = by_phandle[number]
        width = clock_cells[provider]
        result.append((provider, tuple(values[pos:pos + width])))
        pos += width
    require(pos == len(values) and not (len(data) % 4), path)
    return result


require(clocks("/consys@18002000") == [("/scpsys@10001000", (2,)),
                                      ("/infracfg_ao@10001000", (102,))], "consys clocks")
require(nodes["/consys@18002000"]["clock-names"] == b"conn\0ccif\0", "consys names")
bring = "/clkitg/bring-up"
require(nodes[bring]["compatible"].rstrip(b"\0") == b"mediatek,clk-bring-up", "bring-up")
listed = clocks(bring)
require(len(listed) == 338, "bring-up count")
require(("/infracfg_ao@10001000", (102,)) in listed, "CCIF4 bring-up")
require(("/scpsys@10001000", (2,)) not in listed, "CONN bring-up")

# Ни в LK, ни в preloader нет прямых адресов гейта CCIF4; preloader правит только DIS.
for data, name in ((lk, "LK"), (pre_path.read_bytes(), "preloader")):
    for addr in (0x100010c0, 0x100010c4, 0x100010c8):
        require(data.count(pack("<I", addr)) == 0, f"{name} CCIF4 {addr:#x}")
pre = pre_path.read_bytes()
require(sha256(pre).hexdigest() == "2f8e72dcf46a9944a6b54ff141d0ea9e4264e2ab3d954490f53fa2acc5b01936",
        "preloader")
require(pre.count(pack("<I", 0x10001220)) == 0 and pre.count(pack("<I", 0x10001250)) == 0,
        "preloader CONN registers")
require(pre.startswith(bytes.fromhex("38b5044646494748"), 0x2e4d4), "preloader function")
require(pre[0x2e4e4:0x2e4e8] == bytes.fromhex("4ff4c050") and
        pre[0x2e4fc:0x2e500] == bytes.fromhex("40f60640"), "preloader DIS masks")
require(unpack_from("<11I", pre, 0x2e5f4) ==
        (0x10006000, 0x0b160001, 0x100012a8, 0x10001258, 0x100012a0, 0x10001228,
         0x10006354, 0x1000616c, 0x10006170, 0x100012a4, 0x100012ac), "preloader literals")
# В LK нет и прямых адресов регистров защиты CONN; это наблюдение, не доказательство.
for addr in (0x10001220, 0x10001228, 0x10001250, 0x10001258, 0x100012a0,
             0x100012a4, 0x100012a8, 0x100012ac):
    require(lk.count(pack("<I", addr)) == 0, f"LK protect {addr:#x}")

print("V382_SOURCE_OK order=18,14,13,16 clear=16,13,14,18 ack=set4,clear0 "
      "dis=1800,c06 lk=ccif102,conn0 mtk=ccif4 mt8186=ign")
