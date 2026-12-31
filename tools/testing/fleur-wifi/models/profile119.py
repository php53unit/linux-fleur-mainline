"""Извлекаем проверки ID и idle с заменой всех обращений на стендовые."""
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
for key in ("CONN_HW_VER","CONSYS_GEN_CONN_CONNSYS_VERSION_OFFSET_ADDR",
            "CONSYS_GEN_CONN_CONNSYS_CONFIG_OFFSET_ADDR","CONSYS_GEN_HW_VER_OFFSET_ADDR",
            "CONSYS_GEN_FW_VER_OFFSET_ADDR","CONSYS_GEN_COM_REG0_OFFSET_ADDR"):
    print(re.search(r"^#define\s+"+key+r"\s+0x[0-9a-fA-F]+",h,re.M).group())
for key in ("polling_consys_chipid_mt6781_gen","consys_polling_goto_idle_mt6781_gen"):
    start=c.index("int "+key+"(")
    body=c[start:c.index("\n}",start)+2]
    body=body.replace("conn_reg.","reg119.").replace("CONSYS_REG_READ","read119")
    body=body.replace("msleep(20);","wait_id119++;").replace("usleep_range(5000, 6000);","wait_idle119++;")
    print("static "+body)
