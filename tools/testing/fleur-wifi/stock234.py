"""Связь таблицы MT6781 с циклом определения ADIE."""
from stock233 import check, path, re, subprocess, wmt

def dump(*args):
    return subprocess.check_output(["aarch64-linux-gnu-objdump", *args, path], text=True)

if not re.search(r"^0+168\s+g\s+O\s+\.data\s+0+268 consys_ic_ops_mt6781$",
                 dump("-t"), re.M):
    raise SystemExit("V234_OPS")
if not re.search(r"^0+220\s+R_AARCH64_ABS64\s+\.text\+0x0+4744$",
                 dump("-r", "-j", ".data"), re.M):
    raise SystemExit("V234_SLOT")
check(wmt, "mtk_wcn_consys_detect_adie_chipid", "@f9405d09 @f9405d08 @d63f0100")
check(wmt, "consys_adie_chipid_detect",
      "@12800034 @528cc6b5 @528cc633 @528cc620 @94000aae @6b13001f "
      "@54000140 @528cc6a0 @94000aaa @34000094 @6b15001f @11000694 "
      "@54fffee1 @528cc6a8 @6b08001f @5a9f0013 @2a1303e0")
if not re.search(r"^0+4744 <consys_adie_chipid_detect>:", wmt, re.M):
    raise SystemExit("V234_ENTRY")
print("V234_DETECT slot=184 order=6631,6635 pairs=3 failure=-1")
