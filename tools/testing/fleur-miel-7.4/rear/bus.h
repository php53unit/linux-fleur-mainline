/* SPDX-License-Identifier: GPL-2.0-only */
/* В паузе передачи отдельно считаем возврат потока, ответы EBUSY
 * и длительность самой длинной попытки получить WACS2. */
struct bus_pause {
	unsigned long long before_us, nap_us, begin_us, retry_us;
	unsigned int busy;
};

static int take_bus(struct lens_io *io, unsigned long long deadline,
		    struct bus_pause *pause)
{
	while (time_us() < deadline) {
		unsigned long long since = time_us();
		int rc = io->begin(&io->view);
		unsigned long long done = time_us();

		if (!rc)
			io->owned = true;
		if (pause && done - since > pause->begin_us)
			pause->begin_us = done - since;
		if (rc != -EBUSY)
			return pause && !rc && done > deadline ? -ETIMEDOUT : rc;
		if (pause)
			pause->busy++;
		if (done >= deadline)
			break;
		usleep_range(20, 40);
		if (pause)
			pause->retry_us += time_us() - done;
	}
	return -ETIMEDOUT;
}

static int share_bus(struct lens_io *io, unsigned long long last_qi,
		     struct bus_pause *pause, bool first)
{
	unsigned long long released, woke, deadline;
	int rc;

	*pause = (struct bus_pause){};
	pause->before_us = time_us() - last_qi;
	/* Пока шина наша, действует короткий предел. Опоздавший
	 * поток не должен отдавать её перед аварийным выключением. */
	if (pause->before_us > MAX_GAP_US)
		return -ETIMEDOUT;
	io->view.end(&io->view);
	io->owned = false;
	released = time_us();
	if (first) {
		rc = runtime_cpus();
		if (rc)
			return rc;
	}
	if (time_us() - last_qi < SHARED_GAP_US)
		usleep_range(50, 85);
	woke = time_us();
	pause->nap_us = woke - released;
	/* Задержка возврата уже израсходовала часть общих 6000 мкс.
	 * Собственные 5500 мкс не должны продлевать это окно. */
	deadline = last_qi + SHARED_GAP_US;
	if (deadline > woke + 5500)
		deadline = woke + 5500;
	return take_bus(io, deadline, pause);
}

static int recover_bus(struct lens_io *io)
{
	return take_bus(io, time_us() + 250000, NULL);
}
