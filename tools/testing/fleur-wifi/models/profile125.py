"""Извлекаем пять обёрток WMT, отключая журнал и подменяя внешние вызовы."""
import hashlib,re,sys,tarfile
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(sys.argv[1]) as t:
    data=t.extractfile(base+"common/common_main/core/wmt_lib.c").read()
if hashlib.sha256(data).hexdigest()!="60118355fc129520edf1a4358644e2d5eaa51827a55cd1c866ec8fa6eb429f42":
    raise SystemExit("wmt_lib.c")
s=data.decode()
for i,key in enumerate(("cmd_tx_timeout","cmd_rx_timeout","coredump_timeout","assert_timeout","before_chip_reset")):
    start=s.index("INT32 wmt_lib_"+key+"_dump(VOID)\n{")
    body=s[s.index("{",start):s.index("\n}",start)+2]
    body=re.sub(r'WMT_(ERR|INFO)_FUNC\(.*?\);','',body)
    body=body.replace("wmt_lib_power_lock_aquire()","acquire125()").replace("wmt_lib_power_lock_release()","release125()")
    body=body.replace("wmt_lib_get_drv_status(WMTDRV_TYPE_WMT) == DRV_STS_POWER_OFF","off125()")
    body=re.sub(r'mtk_(wcn|wnc)_consys_'+key+r'_dump\(\)',f'dump125({i})',body)
    print(f"static int wrapper125_{i}(void)\n"+body)
