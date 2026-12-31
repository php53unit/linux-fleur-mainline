# Берём только условие до /check-memory. В госте меняются лишь файлы в RAM.
dtb="$archive/slot-b-v65-wifi-boot/files/checked-merged.dtb"
echo "5ff2d69d0cc74e385ac3cff854792ce67c1eb7b8a079787c75fa1c960d9c03d8  $dtb" | sha256sum -c -
for node in msdc0@11230000 ufshci@11270000 msdc1@11240000 pwrap@1000d000; do
    test "$(fdtget -ts "$dtb" "/$node" status)" = disabled
done
test "$(fdtget -ts "$dtb" /pwrap@1000d000 compatible)" = mediatek,mt6781-pwrap
test "$(fdtget -tx "$dtb" /pwrap@1000d000 reg)" = '0 1000d000 0 1000'
gzip -dc ram307.gz | cpio --quiet -i --to-stdout init >init310
python3 - "$dtb" <<'PY'
import subprocess, sys
from pathlib import Path

def prop(node, key):
    data = subprocess.check_output(["fdtget", "-tbx", sys.argv[1], node, key])
    return "".join("\\%03o" % int(v, 16) for v in data.split())

s = Path("init310").read_text()
i = s.index("if awk '{for(i=1;i<=NF;i++)")
j = s.index("/check-memory && insmod /miel-pwrap.ko && insmod /miel-sd.ko; then", i)
gate = s[i:j].replace("/proc/", "./") + "true; then echo pass; else echo stop; fi"
p = Path("vm-init")
fixture = """mkdir /run/gate310
cd /run/gate310
mkdir -p device-tree/chosen device-tree/memory
"""
for node, key in [("/chosen", "xiaomi,miel-v9-root"), ("/chosen", "xiaomi,miel-v16"), ("/memory", "reg")]:
    fixture += f"printf '{prop(node, key)}' >device-tree{node}/{key}\n"
fixture += """gate310() {
""" + gate + """
}
echo androidboot.slot_suffix=_b >cmdline
test "$(gate310)" = stop
echo V19_VM_STATIC=stop
printf '\\000\\000\\000\\000\\100\\000\\000\\000\\000\\000\\000\\002\\000\\000\\000\\000' >device-tree/memory/reg
test "$(gate310)" = pass
echo V19_VM_MODEL_8G=pass
echo androidboot.slot_suffix=_a >>cmdline
test "$(gate310)" = stop
echo V19_VM_DUPLICATE=stop
cd /run/miel-v19
"""
p.write_text(p.read_text().replace("insmod /miel-wmt-memory.ko", fixture + "insmod /miel-wmt-memory.ko"))
PY
source "$lab/guest309.sh"
