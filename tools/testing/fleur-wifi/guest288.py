# Только временные файлы гостя v285. Один поставщик и один инициатор.
from pathlib import Path


def edit(file, old, new):
    path = Path(file)
    data = path.read_text()
    if data.count(old) != 1:
        raise SystemExit(old)
    path.write_text(data.replace(old, new))


edit("probe281.c", "static int enabled281", """
static struct task_struct *reader288, *balance288;
static int reads288, answer288, scenario288, balanced288;

static int enabled281""")
edit("probe281.c", "return state;", """if (READ_ONCE(reader288) == current) {
		if (scenario288 != 4)
			reads288++;
		answer288 = scenario288 == 3 ? -EAGAIN : state;
		/* Смена состояния непосредственно после выборки ядра. */
		if (scenario288 == 2)
			state = 0;
		return answer288;
	}
	return state;""")
edit("probe281.c", "stops++;", """if (READ_ONCE(balance288) == current) {
		WRITE_ONCE(balance288, NULL);
		balanced288++;
		return 0;
	}
	stops++;""")
edit("restore47.h", 'v = regulator_get_exclusive(dev, "fleur-virt281");',
     """reads288 = balanced288 = 0;
	answer288 = -ENODATA;
	WRITE_ONCE(reader288, current);
	v = regulator_get_exclusive(dev, "fleur-virt281");
	WRITE_ONCE(reader288, NULL);""")
edit("restore47.h", "if (regulator_get_drvdata(v) != miel_vcn18_commit44 ||",
     """/* Не освобождаем дескриптор вслепую при неизвестном учёте. */
	if (reads288 != 1 || regulator_get_drvdata(v) != miel_vcn18_commit44) {
		r->rail = v;
		r->blocked = true;
		return r->result = -EUCLEAN;
	}
	if (answer288) {
		r->blocked = true;
		ret = answer288;
		if (answer288 > 0) {
			/* Только виртуальный поставщик. Снимаем голос без change50. */
			WRITE_ONCE(balance288, current);
			ret = regulator_disable(v);
			WRITE_ONCE(balance288, NULL);
			if (ret || balanced288 != 1) {
				r->rail = v;
				return r->result = -EUCLEAN;
			}
			ret = -EBUSY;
		}
		regulator_put(v);
		return r->result = ret;
	}
	if (regulator_get_drvdata(v) != miel_vcn18_commit44 ||""")
src = Path("probe285.c").read_text()
src = src.replace("static int open50(struct device *dev) {", """static int opened288;
static int open50(struct device *dev) { opened288++;""")
src = src.replace("if (on != state)", """if (!on && !checks && (scenario288 == 1 || scenario288 == 2 || scenario288 == 4)) {
		checks++;
		state = 1;
		return 0;
	}
	if (on != state)""")
src = src.replace("inject = 0; inject < 4; inject++",
                  "scenario288 = 0; scenario288 < 5; scenario288++")
src = src.replace("released285 = writes284", "opened288 = released285 = writes284")
i = src.index('		pr_info("PROBE285 inject')
j = src.index('		if (r.rail)', i)
src = src[:i] + r'''		pr_info("PROBE288 case=%d start=%d answer=%d balanced=%d opens=%d writes=%d final=%d users=%u retained=%d\n",
			scenario288, rc, answer288, balanced288, opened288, writes284,
			state, READ_ONCE(rdev->use_count), !!r.rail);
''' + src[j:]
# При потере отметки оставляем голос до отдельной очистки стенда.
src = src.replace(
    "rc = regulator_disable(r.rail);",
    "rc = READ_ONCE(rdev->use_count) ? regulator_disable(r.rail) : 0;")
Path("probe288.c").write_text(src.replace("PROBE285", "PROBE288"))
