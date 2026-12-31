# Изменяем только временные копии пробы и проверенного заголовка v53.
python3 - <<'PY'
from pathlib import Path

def replace(file, old, new):
    path = Path(file)
    source = path.read_text()
    if source.count(old) != 1:
        raise SystemExit(old)
    path.write_text(source.replace(old, new))

replace("probe281.c", "static int state, starts, stops;", """
static void acknowledge283(void);
static int state, starts, stops, writes283;
""")
replace("probe281.c", "starts++;", "starts++;\n\tacknowledge283();")
replace("probe281.c", "if (starts)\n\t\tstate = 0;", """if (starts) {
		writes283++;
		state = 0;
	}""")
replace("probe283.c", '#include "restore47.h"', """
static bool ack283;

static void acknowledge283(void)
{
	guard(mutex)(&lock46);
	if (caller48 == current && inject != 2)
		ack283 = true;
}
#include "restore47.h" """.rstrip())
replace("probe283.c", "checks == 2 && inject)", "checks == 2 && inject == 1)")
replace("probe283.c", "inject < 2", "inject < 3")
replace("probe283.c", "checks = state", "writes283 = checks = state")
replace("probe283.c", "PROBE282", "PROBE283")
replace("probe283.c", "state=%d", "state=%d off_writes=%d")
replace("probe283.c", "r.blocked, state);", "r.blocked, state, writes283);")
replace("restore47.h", "struct regulator *v;", "struct regulator *v;\n\tbool acquired;")
replace("restore47.h", "caller48 = current;", """/* Не переносим подтверждение из предыдущего сеанса. */
		ack283 = false;
		caller48 = current;""")
replace("restore47.h", "caller48 = NULL;", """acquired = ack283 && caller48 == current;
		caller48 = NULL;""")
# При успешном API голос уже учтён. Возвращаем его через штатного работника.
replace("restore47.h", "if (regulator_is_enabled(v) != 1", "if (!acquired || regulator_is_enabled(v) != 1")
PY
