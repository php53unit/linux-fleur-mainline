/* SPDX-License-Identifier: GPL-2.0-only */
#include "idle.h"
/* В CON1 слово 0x0600 задаёт код 3, в CON2 то же слово означает RG и DA. */
#define STBTD_THREE 0x0600u /* CON1 */
#define OCFB_RG   0x0200u /* CON2 */
#define OCFB_DA   0x0400u
#define OC_BIT    0x1000u
#define READY_US  350
#define SETTLE_US 5000u
#define START_HOLD_US 100000u
#define SHARED_GAP_US 6000u
#define MAX_GAP_US 1500u

#include "bus.h"

struct pulse {
	struct bus_pause pause;
	unsigned long long max_private_us, max_share_us;
	bool last_share;
	struct idle_state before, armed, after;
	unsigned int qi, cfg, ready_us, grant_us;
	unsigned long long samples, end_us, clear_us, max_gap_us, handoff_us, handoffs;
	unsigned long long cfg_us, raw_us, irq_us, qi_us, not_ready_us, en_us, prev_begin_us, first_off_us;
	bool attempted, issued, da_seen, raw, irq, lost, restored;
	bool post_da, post_oc, post_irq;
};

static bool expected(const struct idle_state *s, unsigned int qi, unsigned int cfg)
{
	return !s->en && s->qi == qi && s->op == 1 && !s->hw &&
	       s->ana == 0x900 && s->aux == 0xd && s->cfg == cfg && !s->load &&
	       !s->trim && !s->clk && s->enabled && !s->masked;
}

static int check_idle(struct lens_io *io, struct idle_state *s,
		      unsigned int qi, unsigned int cfg)
{
	int rc = snapshot(io, s);

	if (rc)
		return rc;
	return expected(s, qi, cfg) && !s->oc && !s->irq ? 0 : -EBUSY;
}

/* При сбое записи проверяем фактическое состояние под той же блокировкой.
 * Возврат настроек возможен только после проверки EN, DA_EN и STB.
 * Для обоих регистров допустимы только исходное и пробное слова.
 * Сначала возвращаем STBTD, запрос OCFB снимаем последним. */
static int restore(struct lens_io *io, struct pulse *p)
{
	struct idle_state s;
	int rc = 0, err, i;
	unsigned int resets = 0, releases = 0;

	for (i = 0; i < 6; i++) {
		usleep_range(300, 450);
		err = snapshot(io, &s);
		if (err) {
			rc = rc ?: err;
			continue;
		}
		p->after = s;
		p->post_da |= !!(s.cfg & OCFB_DA);
		p->post_oc |= !!s.oc;
		p->post_irq |= !!s.irq;
		if (p->post_da || p->post_oc || p->post_irq)
			rc = rc ?: -EIO;
		if (s.en || s.op != 1 || s.hw || (s.qi && s.qi != STBTD_THREE) ||
		    (s.cfg & ~(OCFB_DA | OCFB_RG)))
			return -ESTALE;
		if (s.qi) {
			if (resets++ >= 2)
				return -EIO;
			err = set_stbtd(io, false);
		} else if (s.cfg & OCFB_RG) {
			if (releases++ >= 2)
				return -EIO;
			err = ocfb_write(io, false);
		} else {
			p->restored = expected(&s, 0, 0);
			return p->restored ? rc : -ESTALE;
		}
		rc = rc ?: err;
	}
	return rc ?: -EIO;
}

static int observe(struct lens_io *io, struct pulse *p, unsigned long long start)
{
	unsigned int v;
	int ret;

	/* Выборки разнесены во времени. Сохраняем момент последнего
	 * чтения каждого признака. На отказе не дочитываем группу. */
	for (;;) {
		unsigned long long gap;
		bool share;

		if (!p->ready_us && time_us() - start >= READY_US)
			break;
		ret = lens_read(io, MT6358_LDO_VIBR_CON2, &p->cfg);
		if (ret)
			return ret;
		p->cfg_us = time_us() - start;
		p->samples++;
		if (p->cfg & OCFB_DA) {
			p->da_seen = true;
			return -EIO;
		}
		if (p->cfg != OCFB_RG)
			return -ESTALE;
		if (!p->ready_us && p->cfg_us >= READY_US)
			break;

		ret = lens_read(io, VCM_OC, &v);
		if (ret)
			return ret;
		p->raw_us = time_us() - start;
		if (v & OC_BIT) {
			p->raw = true;
			return -EIO;
		}
		if (!p->ready_us && p->raw_us >= READY_US)
			break;

		ret = lens_read(io, VCM_IRQ, &v);
		if (ret)
			return ret;
		p->irq_us = time_us() - start;
		if (v & OC_BIT) {
			p->irq = true;
			return -EIO;
		}
		if (!p->ready_us && p->irq_us >= READY_US)
			break;

		ret = lens_read(io, VCM_QI, &p->qi);
		if (ret)
			return ret;
		p->qi_us = time_us() - start;
		if ((p->qi & ~0xc000u) != STBTD_THREE)
			return -ESTALE;
		if ((p->qi & 0x8000) && !p->en_us)
			p->en_us = p->qi_us;
		if ((p->qi & 0xc000) != 0xc000) {
			if (p->ready_us ||
			    (!(p->qi & 0x8000) && (p->en_us || (p->qi & 0x4000)))) {
				p->lost = true;
				return -EIO;
			}
			p->prev_begin_us = p->irq_us;
			p->not_ready_us = p->qi_us;
			continue;
		}
		if (!p->ready_us) {
			p->ready_us = p->qi_us;
			if (p->ready_us > READY_US)
				return -ETIMEDOUT;
		}
		/* На старте сохраняем непрерывный опрос. Управлять линзой
		 * можно лишь после пяти миллисекунд устойчивой готовности. */
		if (p->qi_us < READY_US)
			continue;
		if (stop_requested())
			return 0;
		if (!supply_allowed())
			return -EHOSTDOWN;
		if (!p->grant_us && p->qi_us >= p->ready_us + SETTLE_US) {
			p->grant_us = p->qi_us;
			grant_lens();
		}
		/* На старте WACS2 остаётся у наблюдателя. При передаче шины
		 * батарее задерживаем команды привода до новой полной выборки. */
		share = p->grant_us && p->qi_us >= START_HOLD_US &&
			p->qi_us - p->handoff_us >= 1000;
		p->last_share = share;
		hold_commands(share);
		preempt_enable();
		if (share) {
			p->handoff_us = p->qi_us;
			p->handoffs++;
			ret = share_bus(io, start + p->qi_us, &p->pause, p->handoffs == 1);
		} else if (time_us() - start - p->qi_us < 50) {
			usleep_range(50, 85);
		}
		preempt_disable();
		gap = time_us() - start - p->qi_us;
		if (share && gap > p->max_share_us)
			p->max_share_us = gap;
		if (!share && gap > p->max_private_us)
			p->max_private_us = gap;
		if (gap > p->max_gap_us)
			p->max_gap_us = gap;
		if (ret)
			return ret;
		if (gap > (share ? SHARED_GAP_US : MAX_GAP_US))
			return -ETIMEDOUT;
	}
	return -ETIMEDOUT;
}

/* Включение выполняем ровно один раз. При первом отказе или завершении
 * опроса следующая команда — выключение. Никаких логов при включённом приводе. */
static int pulse_once(struct lens_io *io, struct pulse *p)
{
	struct idle_state stage;
	unsigned long long start;
	unsigned int en = 1;
	int rc, stop, verify, cleanup;

	if (p->attempted)
		return -EALREADY;
	p->attempted = true;
	if (!supply_allowed() || stop_requested())
		return -EHOSTDOWN;
	rc = check_idle(io, &p->before, 0, 0);
	if (rc)
		return rc;
	rc = ocfb_write(io, true);
	if (!rc) {
		usleep_range(200, 300);
		rc = check_idle(io, &stage, 0, OCFB_RG);
	}
	if (!rc)
		rc = set_stbtd(io, true);
	if (!rc) {
		usleep_range(200, 300);
		rc = check_idle(io, &stage, STBTD_THREE, OCFB_RG);
	}
	if (rc)
		return restore(io, p) ?: rc;

	/* Запуск и каждая выборка выполняются без вытеснения.
	 * Прерывания остаются разрешёнными. */
	preempt_disable();
	rc = check_idle(io, &p->armed, STBTD_THREE, OCFB_RG);
	if (!rc && (!supply_allowed() || stop_requested()))
		rc = -EHOSTDOWN;
	if (!rc) {
		start = time_us();
		rc = power(io, true, &p->issued);
		if (!rc)
			rc = observe(io, p, start);
		/* Отзыв допуска без ожидания завершения I²C и без парковки. */
		revoke_lens();
		/* Закрытие может совпасть с первой выборкой после передачи
		 * шины. Снимаем ожидание только после запрета команд линзе. */
		hold_commands(false);
		p->end_us = time_us() - start;
		if (p->issued && !io->owned) {
			/* Запрашиваем шину повторно только для отключения.
			 * Команда поверх чужой транзакции недопустима. */
			preempt_enable();
			stop = recover_bus(io);
			if (stop || !io->owned)
				return -ENOLINK;
			preempt_disable();
		}
		if (p->issued) {
			stop = power(io, false, NULL);
			p->first_off_us = p->clear_us = time_us() - start;
			verify = lens_read(io, VCM_EN, &en);
			if (verify || en) {
				stop = power(io, false, NULL) ?: (stop ?: -EIO);
				p->clear_us = time_us() - start;
				verify = lens_read(io, VCM_EN, &en);
			}
			rc = verify ?: stop ?: (en ? -EIO : rc);
		}
	}
	preempt_enable();
	cleanup = restore(io, p);
	return rc ?: cleanup;
}
