# Одноканальная модель v298. Не меняем очередь ядра и код клиента.
from pathlib import Path

s = Path("probe298.c").read_text()
s = s.replace("static bool stale298;", "static bool stale298;\nstatic int completion299;")
s = s.replace("rc = pm_finish51(channel50,", "rc = completion299 ?: pm_finish51(channel50,")
s = s.replace("sent++;", """sent++;
	/* Ошибка внутри submit не доказывает отсутствия передачи. */
	if (mode == 3 && sent == 2)
		return -ESTALE;""")
s = s.replace("	driver = pm_send51(ch, msg);\n	return driver;", """
	struct pm51 *pm = ch->con_priv;
	unsigned int before = pm->issued;

	completion299 = 0;
	driver = pm_send51(ch, msg);
	if (!driver)
		return 0;
	if (driver != -ESTALE || !pm->poisoned)
		return driver;
	/* Завершаем запрос асинхронно после публикации active_req.
	 * Только отказ до увеличения issued означает отмену до submit. */
	completion299 = pm->issued == before && !pm->pending ? -ECANCELED : -EIO;
	schedule_work(&reply298);
	return 0;""")
s = s.replace("mode < 3", "mode < 4").replace("PROBE298", "PROBE299")
if s.count("completion299") != 4 or s.count("mode == 3") != 1:
    raise SystemExit("adapter299")
Path("probe299.c").write_text(s)
