"""Извлечение последовательности CPU probe без выполнения MMIO."""
import tarfile,sys,re,hashlib
base="MTK_kernel_modules-a548129c64029e3eb12a6d73270a0dd43a459569/connectivity/"
with tarfile.open(sys.argv[1]) as t:
    def read(path,sha):
        data=t.extractfile(base+"common/common_main/platform/"+path).read()
        if hashlib.sha256(data).hexdigest()!=sha:
            raise SystemExit(path)
        return data.decode()
    s=read("mt6781_dbg.c","f866a222fa0ab8c2e47a3973abd324cdaebc145b8e3a44ae0e29ad9f55703b79")
if not re.search(r'g_mapped_reg_table\[\]\s*=\s*\{\s*\{\s*0x18007000,\s*NULL,\s*0x17C',s):
    raise SystemExit("HIF")
rows=s.split('g_conn_mcu_cpu_probe[] = {')[1].split('};')[0].strip().splitlines()
if len(rows)!=5:
    raise SystemExit("CPU probe")
for i,row in enumerate(rows):
    action,bank,off,val,mask=row.strip(" \t{},").split(",")
    if action.strip()!=("DUMP_ACT_READ" if i in (2,4) else "DUMP_ACT_WRITE") or int(bank)!=0:
        raise SystemExit(row)
    print("{%s, %s, %s}," % (off.strip(),val.strip(),mask.strip()))
