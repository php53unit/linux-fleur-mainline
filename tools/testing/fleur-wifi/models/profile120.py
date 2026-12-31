"""Извлекаем сброс и опрос с подменой ввода-вывода в госте."""
import tarfile,sys,re,hashlib
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(sys.argv[1]) as t:
    def read(path,sha):
        data=t.extractfile(base+"common/common_main/platform/"+path).read()
        if hashlib.sha256(data).hexdigest()!=sha:
            raise SystemExit(path)
        return data.decode()
    c=read("mt6781_pos_gen.c","a775a6e5261184e340d4d85edb4e69961111a4dbae3e125a5574cabbdf85b303")
    h=read("include/mt6781_pos_gen.h","3500884929695656fbdc0a7ab70f121065f73522870cd143a6b1e3078d7df8fb")
print(re.search(r"^#define\s+CONSYS_GEN_WDT_SWSYSRST_OFFSET_ADDR\s+0x[0-9a-fA-F]+",h,re.M).group())
for name in ("void consys_hw_reset_bit_set_mt6781_gen","int consys_polling_goto_idle_mt6781_gen"):
    start=c.index(name+"(")
    body=c[start:c.index("\n}",start)+2]
    body=body.replace("_mt6781_gen","_120").replace("conn_reg.","reg120.")
    body=body.replace("CONSYS_REG_WRITE_MASK","write120").replace("CONSYS_REG_READ","read120")
    print("static "+body.replace("usleep_range(5000, 6000);","delay120++;"))
