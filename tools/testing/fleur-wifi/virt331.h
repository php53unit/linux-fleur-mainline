// SPDX-License-Identifier: GPL-2.0-only
struct test331 {
	struct start331 path;
	int fail, next, proofs, down, stop_fail;
	bool bad;
};

#define test331_of(p) container_of(p, struct test331, path)

static int resources331(struct start331 *p)
{
	return test331_of(p)->fail == RESOURCES331 ? -ENODEV : 0;
}

static int proof331(struct start331 *p)
{
	struct test331 *t = test331_of(p);
	struct idle325 e = { true, true, true, true, true, true };
	struct proof323 owner = { true, true, true, true, locked321, 18, 1, 4 };
	u32 gps[4];

	memcpy(gps, device318.field[0], sizeof(gps));
	gps[0] += 64;
	t->proofs++;
	if (t->fail == 6 && t->proofs == 3)
		e.drained = false;
	if (t->fail == 7)
		gps[3]++;
	return quiet325(e) && reuse323(&owner, &device318, gps) ? 0 : -EBUSY;
}

static int switch331(struct start331 *p, enum phase331 phase, bool on)
{
	struct test331 *t = test331_of(p);

	if (on) {
		t->bad |= phase != ++t->next || phase != t->proofs;
		return phase == t->fail ? -ETIMEDOUT : 0;
	}
	t->bad |= phase != t->next - t->down++;
	return phase == t->stop_fail ? -EIO : 0;
}

static int ready331(struct start331 *p)
{
	struct test331 *t = test331_of(p);

	t->bad |= t->next != RELEASE331 || t->proofs != READY331;
	return t->fail == READY331 ? -ESTALE : 0;
}

static int check331(struct session318 *s)
{
	static const int errors[] = { -ENODEV, -ETIMEDOUT, -ETIMEDOUT,
		-ETIMEDOUT, -ETIMEDOUT, -ESTALE, -EBUSY, -EBUSY, -EIO, 0, -ESTALE,
		-ENODEV, -ENODEV, -ERANGE, -ERANGE };
	static const int count[] = { 0, 1, 2, 3, 4, 4, 2, 0, 0, 4, 4, 0, 0, 0, 0 };
	unsigned int i, writes = writes318;

	for (i = 0; i < ARRAY_SIZE(errors); i++) {
		struct resource window = DEFINE_RES_MEM(0x10000000, SZ_4K);
		struct test331 t = {
			.path = {
				.axi = i == 11 ? NULL : &window, .irq = i == 12 ? 0 : 1,
				.dma_mask = i == 13 ? 0xffffff : U32_MAX,
				.resources = resources331, .proof = proof331,
				.switch_power = switch331, .ready = ready331,
			},
			.fail = i == 10 ? READY331 : i,
			.stop_fail = i == 10 ? RELEASE331 : 0,
		};
		struct adapter318 a = { .owner = lease318, .session = { .mem = s->mem, .expected = s->expected,
			.validate = s->validate, .step = s->step } };
		struct reserved_mem wifi = *s->mem->wifi;
		struct miel_bounds pools = { s->mem->conn, &wifi };
		int rc;

		if (i == 14)
			wifi.size--;
		a.session.mem = &pools;

		/* Каждый сценарий получает отдельный завершённый транспорт. */
		mutex_init(&a.session.guard);
		if (i == 8)
			a.session.expected.field[0][0]++;
		rc = run331(&a.session, &t.path);
		if (rc != errors[i] || t.next != count[i] ||
		    run331(&a.session, &t.path) != -EACCES)
			return -EINVAL;
		if (!rc && (t.down || stop331(&t.path)))
			return -EINVAL;
		if (t.bad || t.down != (i == 10 ? 1 : count[i]) ||
		    t.path.stop_error != (i == 10 ? -EIO : 0) || writes != writes318)
			return -EINVAL;
	}
	pr_info("MIEL19 V331 cases=15 stages=4 ready=1 retry=blocked stop_fault=held\n");
	return 0;
}
