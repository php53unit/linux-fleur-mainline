// SPDX-License-Identifier: GPL-2.0-only
/* Только VIRT340. Меняем входные слова модели, сохраняя классификатор v375. */
static int replay376(const struct miel_wmt_regions *w, const struct model340 *base)
{
	struct model340 m = *base;
	struct emi_result r;
	unsigned int i;

	m.calls = 0;
	for (i = WIFI; REPLAY376 < 3 && i <= CONN; i++) {
		m.words[i][SA] = 0;
		m.words[i][EA] = 0;
	}
	if (REPLAY376 == 0)
		memset(m.words, 0, sizeof(m.words));
	if (REPLAY376 == 2)
		m.words[WIFI][APC0] |= BIT(31);
	/* Разные APC1 обнаруживают перестановку слов или регионов в отчёте. */
	if (REPLAY376 == 3) {
		m.words[WIFI][EA] = m.words[WIFI][SA] - 1;
		m.words[WIFI][APC1] = 0x123456;
		m.words[CONN][EA]--;
		m.words[GPS][APC1] = 0x654321;
	}
	if (REPLAY376 == 4)
		m.words[GPS][APC0] ^= 1;
	r = observe(w, read340, &m);
	if (!r.complete || r.match || r.calls != 24 ||
	    strcmp(reason340(&r, true), REPLAY376 >= 3 ? "gps-conflict" : "profile-mismatch"))
		return -EINVAL;
	for (i = WIFI; REPLAY376 < 3 && i <= CONN; i++)
		if (strcmp(r.range[i], "zero") || strcmp(r.policy[i], "unknown"))
			return -EINVAL;
	pr_info("V376 model=%d apc18=%08x apc27=%08x gps=%s\n",
		REPLAY376, r.words[WIFI][APC0], r.words[CONN][APC0], r.range[GPS]);
	report340(&r, true);
	return 0;
}
