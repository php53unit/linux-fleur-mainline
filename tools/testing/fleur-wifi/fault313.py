"""Искажаем только ответ последней группы в лабораторной копии адаптера."""
from pathlib import Path
import sys

kit = Path(sys.argv[1])
p = Path("emi/miel-emi.c")
s = p.read_text()
i = s.index("\tif (received264 == 4)")
j = s.index("\treturn 0;", i)
s = s[:i] + """	if (received264 == 4)
		rx->apc ^= BIT(31);
""" + s[j:]
s = s.replace("return miel_submit(&bounds, r, &bus264);", r"""int ret = miel_submit(&bounds, r, &bus264);

	pr_info("MIEL19 V313 region=%u rc=%d count=%u failed=%u locked=%u\n",
		r->rg_num, ret, received264, bus264.failed, bus264.locked);
	return ret;""")
# Считаем все входы, включая отклонённые до сохранения пакета.
s = s.replace("if (!1 && id == 18", r'pr_info("EMI313 exchange\n");' + "\n\tif (!1 && id == 18")
p.write_text(s)
# Оставляем адаптер загруженным между двумя попытками в каждом проходе.
init = (kit / "vm-init").read_text()
Path("vm-init").write_text(init.replace("reject_gen4m 95", "reject_gen4m 5\n    reject_gen4m 13"))
expected = (kit / "expected.txt").read_text().replace("transport=none", "transport=ram264")
Path("expected.txt").write_text(expected.replace("MIEL19 Gen4m WMT_EMI27=-95 before_wiphy=1", """MIEL19 V313 region=27 rc=0 count=2 failed=0 locked=0
MIEL19 V313 region=18 rc=-5 count=4 failed=1 locked=0
MIEL19 Gen4m soc2_2 files=7 sha256=ok adie=unknown
MIEL19 V313 region=27 rc=-13 count=4 failed=1 locked=0
MIEL19 Gen4m WMT_EMI27=-13 before_wiphy=1"""))
