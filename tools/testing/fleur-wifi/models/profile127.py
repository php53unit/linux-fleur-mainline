"""Переносим MTCMOS в гостя с подменой всех обращений к аппаратуре."""
import sys,re,hashlib,tarfile
from pathlib import Path
def checked(data,digest):
    if hashlib.sha256(data).hexdigest()!=digest:
        raise SystemExit(digest)
    return data.decode()
pg=checked((Path(sys.argv[1]).parent/"xiaomi/drivers/clk/mediatek/clk-mt6781-pg.c").read_bytes(),
           "3f04f9a849615d2494c8e0a19d03f2423a00cc4951caa3a990c73b8bd148e9a2")
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/platform/"
with tarfile.open(sys.argv[1]) as t:
    c=checked(t.extractfile(base+"mt6781_pos_gen.c").read(),"a775a6e5261184e340d4d85edb4e69961111a4dbae3e125a5574cabbdf85b303")
    h=checked(t.extractfile(base+"include/mt6781_pos_gen.h").read(),"3500884929695656fbdc0a7ab70f121065f73522870cd143a6b1e3078d7df8fb")
def body(s,key):
    i=s.index(key)
    return s[i:s.index("\n}",i)+2]
s=body(pg,"int spm_mtcmos_ctrl_conn(int state)")
for key,val in re.findall(r"^#define\s+(\w+)\s+(\(.*\))$",pg,re.M):
    if key.startswith("CONN_PROT_STEP") or key in ("PWR_ISO","PWR_RST_B","PWR_CLK_DIS","PWR_ON","PWR_ON_2ND","CONN_PWR_STA_MASK"):
        s=re.sub(r"\b"+key+r"\b",val,s)
s=s.replace("spm_write(","wr127(").replace("spm_read(","rd127(")
s=s.replace("ram_console_update();","if (++wait127 >= 8) return -ETIMEDOUT;")
s=s.replace("INCREASE_STEPS;","step127++;").replace("DBG_STEP = 0;","step127 = 0;")
s=s.replace("DBG_ID = DBG_ID_CONN;","").replace("DBG_STA = state;","")
s=s.replace("STA_POWER_DOWN","0").replace("SPM_PROJECT_CODE","0")
s=re.sub(r"\b(INFRA_TOPAXI_PROTECTEN\w+|POWERON_CONFIG_EN|CONN_PWR_CON|PWR_STATUS(?:_2ND)?)\b",r"R127_\1",s)
print("#ifdef IGNORE_MTCMOS_CHECK\n#error unexpected_FPGA\n#endif\nstatic "+s)
s=body(c,"void consys_bus_timeout_config_mt6781_gen(void)")
off=re.search(r"#define CONSYS_GEN_BUSHANGCR_OFFSET_ADDR\s+(0x\w+)",h).group(1)
print("static "+s.replace("conn_reg.mcu_base","base127").replace("CONSYS_REG_WRITE","cfg127").replace("CONSYS_GEN_BUSHANGCR_OFFSET_ADDR",off))
