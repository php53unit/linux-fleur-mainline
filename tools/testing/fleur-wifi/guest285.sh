# Сохраняем отметку входа в enable независимо от подтверждения результата.
python3 - <<'PY'
from pathlib import Path

def edit(file, old, new):
    p = Path(file)
    s = p.read_text()
    if s.count(old) != 1:
        raise SystemExit(old)
    p.write_text(s.replace(old, new))

edit("probe281.c", "static bool cleanup284;", """static bool cleanup284;
static bool entered285;
static bool release285(void);""")
edit("probe281.c", "starts++;", "entered285 = true;\n\tstarts++;")
edit("probe281.c", "return change50(false);",
     "return release285() ? 0 : change50(false);")
edit("restore47.h", "bool blocked;", "bool blocked, skipped;")
edit("restore47.h", "ack283 = false;", "entered285 = false;\n\t\tack283 = false;")
edit("restore47.h", "caller48 = NULL;", """r->skipped = !ret && !entered285 && !ack283 && caller48 == current;
		caller48 = NULL;""")
edit("restore47.h", "restore_task50 = current;", """restore_task50 = current;
		pending285 = r->skipped && r->blocked;""")
edit("restore47.h", "restore_task50 = NULL;", """pending285 = false;
		restore_task50 = NULL;""")
edit("probe284.c", '#include "restore47.h"', """
static bool pending285;
static int released285;

static bool release285(void)
{
	guard(mutex)(&lock46);
	/* Одноразовый допуск только внутри синхронного disable работника.
	 * При неизвестном результате не обходим проверку change50. */
	if (!pending285 || restore_task50 != current || !channel50 ||
	    owner46.held || owner46.blocked || entered285 || ack283)
		return false;
	pending285 = false;
	released285++;
	return true;
}
#include "restore47.h" """.rstrip())
edit("probe284.c", "inject < 3", "inject < 4")
edit("probe284.c", "inject == 1)\n\t\tstate = 1;", """(inject == 1 || inject == 3)) {
		state = 1;
		/* Для отрицательной пробы нет достоверного признака пропуска. */
		if (inject == 3)
			owner46.blocked = true;
	}""")
edit("probe284.c", "writes284 = writes283", "released285 = writes284 = writes283")
edit("probe284.c", "if (r.rail) {\n\t\t\tint retry", "if (r.blocked) {\n\t\t\tint retry")
edit("probe284.c", "writes=%d state=%d", "writes=%d state=%d released=%d")
edit("probe284.c", "writes284, state);", "writes284, state, released285);")
Path("probe285.c").write_text(Path("probe284.c").read_text().replace("PROBE284", "PROBE285"))
PY
