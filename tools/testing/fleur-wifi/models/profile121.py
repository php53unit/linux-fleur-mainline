"""Подмена MMIO и диагностического вывода для гостя."""
import tarfile,sys,re,hashlib
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(sys.argv[1]) as t:
    def read(path,sha):
        data=t.extractfile(base+"common/common_main/platform/"+path).read()
        if hashlib.sha256(data).hexdigest()!=sha:
            raise SystemExit(path)
        return data.decode()
    c=read("mt6781.c","4a849ac308a9b23bd909c421f10e94ec1841343fb4910b92bcb6468ff7a292e2")
    h=read("include/mt6781.h","141795031fd0a79ba1408a01735bf3b48496bbb5f9a20ec7f6585650c5c307dc")
    hw=read("mtk_wcn_consys_hw.c","446240abacab0ae170fa9119d91e4758ab1c653581b9593bfc66d70f776ace12")
for key in ("CONN_HIF_ON_BASE_ADDR","CONSYS_CPUPCR_OFFSET","CONSYS_SW_DBG_CTL"):
    print(re.search(r"^#define\s+"+key+r"\s+.*",h,re.M).group())
def emit(src,name):
    start=src.index(name+"\n{")
    body=src[start:src.index("\n}",start)+2]
    for a,b in [("SIZE_T","unsigned long"),("UINT32","u32"),("INT32","int"),("VOID","void"),
                ("conn_reg.","reg121."),("CONSYS_REG_READ","read121"),
                ("WMT_PLAT_PR_INFO","log121"),("WMT_ERRCODE_POLL_NOT_GOTO_IDLE","EIO"),
                ("consys_polling_goto_idle_mt6781_gen","consys_polling_goto_idle_120"),
                ("wmt_consys_ic_ops->","ops121.")]:
        body=body.replace(a,b)
    print("static "+body)
emit(c,"INT32 consys_is_host_csr(SIZE_T addr)")
print("static struct { int (*consys_ic_is_host_csr)(unsigned long); int (*consys_ic_check_reg_readable)(void); } ops121 = {consys_is_host_csr, denied121};")
emit(hw,"INT32 mtk_consys_check_reg_readable_by_addr(SIZE_T addr)")
emit(c,"UINT32 consys_read_cpupcr(VOID)")
emit(c,"INT32 consys_polling_goto_idle(VOID)")
