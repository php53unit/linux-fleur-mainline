"""Только virt. Сохраняем отказ транспорта при выгрузке клиентов WMT."""
from pathlib import Path

p = Path("emi/miel-emi.c")
s = p.read_text().replace("#include <linux/module.h>", """#include <linux/module.h>
#include <linux/mutex.h>
static DEFINE_MUTEX(guard314);""")
s = s.replace("int ret = miel_submit(&bounds, r, &bus264);", """int ret;
	bool failed;

	mutex_lock(&guard314);
	failed = bus264.failed;
	ret = miel_submit(&bounds, r, &bus264);
	/* Потеря состояния при выгрузке разрешила бы повтор частичной записи. */
	if (!failed && bus264.failed)
		__module_get(THIS_MODULE);""")
s = s.replace("bus264.failed, bus264.locked);", "bus264.failed, bus264.locked);\n\tmutex_unlock(&guard314);")
p.write_text(s)

p = Path("vm-init")
s = p.read_text().replace("for pass in 1 2;", """insmod ./miel-emi.ko
rmmod miel_emi
test ! -d /sys/module/miel_emi
insmod ./miel-emi.ko
for pass in 1 2;""")
s = s.replace("miel-emi miel-diag", "miel-diag").replace("miel_diag miel_emi;", "miel_diag;")
s = s.replace("    reject_gen4m 5\n", "    if test \"$pass\" = 1; then reject_gen4m 5; fi\n")
s = s.replace("done\nrmmod vm_pmic\nrmmod miel_wmt_memory", """    test "$(cat /sys/module/miel_emi/refcnt)" = 1
    if rmmod miel_emi; then exit 1; fi
    test "$(cat /sys/module/miel_emi/refcnt)" = 1
    echo V19_VM_HOLD=1
done""")
p.write_text(s)

p = Path("expected.txt")
first, second = p.read_text().split("V19_VM_PASS=2\n")
memory, wmt, fw = second.splitlines()[:3]
retry = second[second.index("MIEL19 V313 region=27 rc=-13"):].split("V19_VM_DONE")[0]
p.write_text(f"{memory}\n{memory}\n" + first.replace(memory + "\n", "") +
             f"V19_VM_HOLD=1\nV19_VM_PASS=2\n{wmt}\n{fw}\n{retry}V19_VM_HOLD=1\nV19_VM_DONE\n")
