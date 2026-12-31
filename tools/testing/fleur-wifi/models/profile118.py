"""Извлекаем настройку AFE с заменой всех обращений на стендовые."""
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
    api=t.extractfile(base+"conninfra/include/conninfra.h").read().decode()
for key in ("CONSYS_GEN_CONN_AFE_CTL_BASE_ADDR","CONSYS_GEN_RG_WBG_PLL_04_OFFSET_ADDR",
            "CONSYS_GEN_RG_WBG_GL5_02_OFFSET_ADDR","CONNINFRA_BUS_CLOCK_WPLL","CONNINFRA_BUS_CLOCK_BPLL"):
    line=re.search(r"^#define\s+"+key+r"\s+0x[0-9a-fA-F]+",h+"\n"+api,re.M)
    print(line.group())
start=c.index("void consys_afe_reg_setting_mt6781_gen(void)\n{")
body=c[start:c.index("\n}",start)+2]
body=body.replace("void __iomem *","u8 *").replace("ioremap(","map118(").replace("iounmap(","end118(")
body=body.replace("CONSYS_REG_WRITE(","write118(")
print("static "+body)
