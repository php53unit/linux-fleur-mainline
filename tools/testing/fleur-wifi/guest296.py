# Та же модель RAM, но с повторным RX в трёх точках доставки.
from pathlib import Path

s = Path(__file__).with_name("probe295.c").read_text()
s = s.replace("static int result, tx, rx;", """static int result, tx, rx, phase;
static u32 clr;""").replace("in[22], set, clr;", "in[22], set;")
s = s.replace("result = rc;", """result = rc;
	/* poll52 уже завершил pm_finish51, но ещё не вызвал приём. */
	if (phase == 2)
		clr |= BIT(21);""")
i = s.index("		if (test == 2)")
j = s.index("stop:", i)
s = s[:i] + r'''		phase = test;
		captured = collect52(&w);
		if (test == 1)
			clr |= RX52;
	}
	poll52(&w.poll.work);
	if (test == 3)
		clr |= RX52;
	words[2] = 0;
	/* При отказе второй запрос не должен попасть в окно передачи. */
	{
		int next = pm_send51(&ch, words);

		pr_info("PROBE296 phase=%d capture=%d clears=%u tx=%d rc=%d rx=%d next=%d issued=%u word=%u stale=%d neighbor=%d\n",
			test, captured, w.clears, tx, result, rx, next,
			w.pm.issued, out[15], !!(clr & RX52), !!(clr & BIT(3)));
	}
''' + s[j:]
s = s.replace("i < 3", "i < 4")
Path("probe296.c").write_text(s)
