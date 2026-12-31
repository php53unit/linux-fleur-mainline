// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include "acp.c"

int main(void)
{
	struct acp_dict_item name = ACP_DICT_ITEM_INIT("alsa.card_name", "Miel MT6781");
	pa_card card = { .use_ucm = true };
	pa_alsa_mapping a = {0}, b = {0};
	pa_alsa_device *old = &a.output, *dev = &b.output;
	struct acp_port speaker = {0}, earpiece = {0};
	struct acp_port *one = &speaker, *two = &speaker;

	card.card.props = ACP_DICT_INIT(&name, 1);
	old->card = dev->card = &card;
	old->mapping = &a;
	dev->mapping = &b;
	a.channel_map.channels = 2;
	a.channel_map.map[0] = PA_CHANNEL_POSITION_FRONT_LEFT;
	a.channel_map.map[1] = PA_CHANNEL_POSITION_FRONT_RIGHT;
	b.channel_map = a.channel_map;
	old->device.ports = &one;
	dev->device.ports = &two;
	old->device.n_ports = dev->device.n_ports = 1;
	dev->ucm_context = &b.ucm_context;
	assert(same_miel_output(old, dev));
	assert(!same_miel_output(NULL, dev));
#define NO_COPY(field, value, restore) do { \
	(field) = (value); \
	assert(!same_miel_output(old, dev)); \
	(field) = (restore); \
} while (0)
	NO_COPY(two, &earpiece, &speaker);
	NO_COPY(speaker.flags, ACP_PORT_HIDDEN, 0);
	NO_COPY(speaker.available, ACP_AVAILABLE_NO, ACP_AVAILABLE_YES);
	NO_COPY(old->device.flags, ACP_DEVICE_HW_VOLUME, 0);
	NO_COPY(old->device.flags, ACP_DEVICE_HW_MUTE, 0);
	NO_COPY(b.channel_map.map[0], PA_CHANNEL_POSITION_FRONT_RIGHT, a.channel_map.map[0]);
	NO_COPY(card.use_ucm, false, true);
	NO_COPY(card.card.props.n_items, 0, 1);
	NO_COPY(dev->device.n_ports, 0, 1);
	one = two = &earpiece;
	a.channel_map.channels = 1;
	a.channel_map.map[0] = PA_CHANNEL_POSITION_MONO;
	assert(!same_miel_output(old, dev));
	b.channel_map = a.channel_map;
	assert(same_miel_output(old, dev));
	puts("MIEL_ACP_UNIT_OK");
	return 0;
}
