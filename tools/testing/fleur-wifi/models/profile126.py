"""Сохраняем ветвления выключения и сброса, заменяем эффекты трассой."""
import hashlib,re,sys,tarfile
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/common/common_main/"
with tarfile.open(sys.argv[1]) as t:
    def read(path,sha):
        data=t.extractfile(base+path).read()
        if hashlib.sha256(data).hexdigest()!=sha:
            raise SystemExit(path)
        return data.decode()
    hw=read("platform/mtk_wcn_consys_hw.c","446240abacab0ae170fa9119d91e4758ab1c653581b9593bfc66d70f776ace12")
    ctrl=read("core/wmt_ctrl.c","6ffdd2ba52d29e450c33b7b8c36f2647d62e11c281fafa248207d17b8e07f9f0")
def body(src,name):
    start=src.index("{",src.index("\nINT32 "+name+"("))
    return src[start:src.index("\n}",start)+2]
for key in ("pwr_off","rst"):
    s=body(hw,"mtk_wcn_consys_hw_"+key)
    s=re.sub(r'WMT_PLAT_PR_\w+\(.*?\);','',s)
    s=s.replace("INT32","int").replace("mtk_wcn_consys_hw_reg_ctrl","power126")
    s=s.replace("mtk_wcn_consys_hw_gpio_ctrl(0)","gpio126()")
    s=s.replace("mtk_consys_set_chip_reset_status","status126")
    s=s.replace("mtk_wcn_soc_restore_wifi_cal_result()","event126(6)")
    for field,fn in [("set_dl_rom_patch_flag","patch126"),("infra_reg_dump","infra126"),
                     ("set_pdma_axi_rready_force_high","pdma126")]:
        token="wmt_consys_ic_ops->consys_ic_"+field
        s=s.replace("if ("+token+")","if (hooks126)").replace(token,fn)
    print("static int "+key+"126(u32 co_clock_type)\n"+s)
s=body(ctrl,"wmt_ctrl_hw_rst").replace("wmt_plat_pwr_ctrl(FUNC_RST)","result126 = rst126(0)")
print("static int ctrl126(void)\n"+s)
