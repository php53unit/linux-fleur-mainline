struct power175 {
	atomic_t refs;
	bool fw;
	u32 polls;
};

static bool acquire175(struct power175 *p, bool grant)
{
	/* Ссылка учитывается и при раннем выходе, и при отказе. */
	atomic_inc(&p->refs);
	if (p->fw) {
		p->polls++;
		if (grant)
			p->fw = false;
	}
	return !p->fw;
}

static int run175(void)
{
	u32 i;

	for (i = 0; i < 128; i++) {
		struct power175 p = { .fw = i & 1 };
		bool sleepy = i & 2, process = false, enable = false;
		int inner = -1;
		u32 status;

		atomic_set(&p.refs, !!(i & 64));
		status = acquire175(&p, i & 4) ? 0 : 0xc0000001;
		if (!status)
			sleepy = false;

		/* Предполагаем снятое событие. Сброс между запросами
		 * блокирует wlanIST независимо от результата первого запроса.
		 */
		if (!(i & 16)) {
			acquire175(&p, i & 8);
			process = !p.fw;
			enable = i & 32;
			inner = atomic_dec_return(&p.refs);
		}
		atomic_dec(&p.refs);
		printk(KERN_INFO "V175_PM %u %x %u %u %u %u %d %d\n", i, status,
		       sleepy, p.polls, process, enable, inner, atomic_read(&p.refs));
	}
	return 0;
}
