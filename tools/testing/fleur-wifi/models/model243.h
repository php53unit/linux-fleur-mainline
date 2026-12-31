#include <linux/mailbox_client.h>
#include <linux/mailbox_controller.h>

struct gate243 {
	bool route, published, fresh;
	unsigned int shutdowns;
};

static int startup243(struct mbox_chan *ch)
{
	struct gate243 *g = ch->con_priv;

	/* Остальные условия v65 считаем выполненными только в этом опыте. */
	if (!g->route || !g->published)
		return -EACCES;
	g->published = false;
	return g->fresh ? 0 : -EACCES;
}

static void shutdown243(struct mbox_chan *ch)
{
	struct gate243 *g = ch->con_priv;

	g->shutdowns++;
}

static int run243(struct device *dev)
{
	static const struct mbox_chan_ops ops = {
		.startup = startup243, .shutdown = shutdown243,
	};
	struct gate243 g = {};
	struct mbox_chan channels[3] = {};
	struct mbox_controller ctrl = {
		.dev = dev, .ops = &ops, .chans = channels,
		.num_chans = ARRAY_SIZE(channels), .txdone_irq = true,
	};
	struct mbox_client client = { .dev = dev };
	struct mbox_chan *ch = &channels[2];
	unsigned int i;
	int ret;

	ch->con_priv = &g;
	ret = mbox_controller_register(&ctrl);
	if (ret)
		return ret;
	for (i = 0; i < 6; i++) {
		g.route = i != 1;
		if (i == 1 || i == 4)
			g.published = true;
		g.fresh = i >= 3;
		ret = mbox_bind_client(ch, &client);
		/* При отказе startup ядро само освобождает канал. */
		if (!ret)
			mbox_free_channel(ch);
		printk(KERN_INFO "V243_BIND %u %d %u %u %u\n",
		       i, ret, g.published, g.shutdowns, !!ch->cl);
	}
	mbox_controller_unregister(&ctrl);
	return 0;
}
