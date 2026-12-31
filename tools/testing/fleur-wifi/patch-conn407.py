"""Привязка одного владельца v407 в копии conn405 после patch-conn406."""
from pathlib import Path
import sys


def once(s, before, after):
    if s.count(before) != 1:
        raise ValueError(before)
    return s.replace(before, after)


p = Path(sys.argv[1])
s = p.read_text(encoding="utf-8")
# Сохраняем один slot_b на модуль, включая версию для гостя.
s = once(s, '#include "slot-b.h"', '')
s = once(s, 'static void run_conn405(', '''static void capture405(struct conn_result *r);
#include "owner407.inc"

static void run_conn405(''')
s = once(s, "if (status == CONN_OK && h->live) {", """if (status == CONN_OK && r->mcu_pre != 0)
			status = CONN_MCU_PRE_FAIL;
		if (status == CONN_OK && h->live) {""")
s = once(s, "if (rc == -EUCLEAN) {", """if (owner407.retained) {
				r->status = rc ? CONN_WLAN_DRAIN_FAIL : CONN_OK;
				/* Не вызываем finish для действующего или изолированного сеанса. */
				return;
			}
			if (rc == -EUCLEAN) {""")
# После успешного AXI probe всё окно 1 МиБ уже занято нашим Gen4m.
s = once(s, 'if (!request_mem_region(start, size, name))', '''if (start >= 0x18000000 && start < 0x18100000 &&
	    size <= 0x18100000 - start && owner407.pdev &&
	    device_is_bound(&owner407.pdev->dev) && !miel_emi_check407())
		return ioremap(start, size);
	if (!request_mem_region(start, size, name))''')
for file in (p, p.with_name('mock405.h')):
    code = s if file == p else file.read_text(encoding='utf-8')
    code = once(code, 'run_conn405(&hw, r);', '''hw.live = &owner407.live;
	owner407.hw = &hw;
	run_conn405(&hw, r);''')
    if file == p:
        code = once(code, 'capture405(&result);', 'run407(&result);')
    else:
        # Потеря подтверждения сразу после регистрации проверяет удержание.
        code = once(code, 'hw.live = &owner407.live;', '''if (scenario == 86)
		owner407.ops.use = no_drain407;
	hw.live = &owner407.live;''')
    file.write_text(code, encoding='utf-8')
