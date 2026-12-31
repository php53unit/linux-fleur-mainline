// SPDX-License-Identifier: GPL-2.0-only
// Запустить перед переходом HiFi → Voice Call → HiFi на внешнем динамике.
#include <pulse/pulseaudio.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

static struct pa_mainloop *loop;
static pa_cvolume initial;
static int muted;
static unsigned int step;
static bool changed;

static void sink(pa_context *ctx, const pa_sink_info *info, int end, void *data)
{
	const char *prefix = "alsa_output.platform-miel-audio-card.";
	const char *name;

	if (end || !info || strncmp(info->name, prefix, strlen(prefix)))
		return;
	name = info->name + strlen(prefix);
	if (!strcmp(name, "HiFi__Speaker__sink")) {
		if (step == 0 || step == 2)
			step++;
	} else if (!strcmp(name, "Voice_Call__Speaker__sink")) {
		if (step == 1)
			step++;
	} else {
		return;
	}
	if (!step)
		return;
	if (!initial.channels) {
		initial = info->volume;
		muted = info->mute;
	}
	printf("%u %s %d", info->index, name, info->mute);
	for (unsigned int i = 0; i < info->volume.channels; i++)
		printf(" %u", info->volume.values[i]);
	putchar('\n');
	fflush(stdout);
	if (!pa_cvolume_equal(&initial, &info->volume) || muted != info->mute)
		changed = true;
}

static void subscribe(pa_context *ctx, pa_subscription_event_type_t type,
		      uint32_t index, void *data)
{
	pa_operation *op;

	if ((type & PA_SUBSCRIPTION_EVENT_TYPE_MASK) == PA_SUBSCRIPTION_EVENT_REMOVE)
		return;
	op = pa_context_get_sink_info_by_index(ctx, index, sink, NULL);
	if (op)
		pa_operation_unref(op);
}

static void ready(pa_context *ctx, void *data)
{
	pa_operation *op;

	switch (pa_context_get_state(ctx)) {
	case PA_CONTEXT_READY:
		pa_context_set_subscribe_callback(ctx, subscribe, NULL);
		op = pa_context_subscribe(ctx, PA_SUBSCRIPTION_MASK_SINK, NULL, NULL);
		if (!op)
			break;
		pa_operation_unref(op);
		op = pa_context_get_sink_info_list(ctx, sink, NULL);
		if (!op)
			break;
		pa_operation_unref(op);
		return;
	case PA_CONTEXT_FAILED:
	case PA_CONTEXT_TERMINATED:
		break;
	default:
		return;
	}
	pa_mainloop_quit(loop, 2);
}

static void finish(pa_mainloop_api *api, pa_time_event *ev,
		   const struct timeval *tv, void *data)
{
	pa_mainloop_quit(loop, step < 3 ? 2 : changed);
}

int main(void)
{
	pa_context *ctx;
	pa_mainloop_api *api;
	struct timeval deadline;
	int status = 2;

	loop = pa_mainloop_new();
	if (!loop)
		return 2;
	api = pa_mainloop_get_api(loop);
	ctx = pa_context_new(api, "Miel volume test");
	if (!ctx)
		return 2;
	pa_context_set_state_callback(ctx, ready, NULL);
	if (pa_context_connect(ctx, NULL, PA_CONTEXT_NOAUTOSPAWN, NULL) < 0)
		return 2;
	// Служба fleur-call-route проверяет профиль раз в пять секунд.
	pa_gettimeofday(&deadline);
	deadline.tv_sec += 8;
	if (!api->time_new(api, &deadline, finish, NULL))
		return 2;
	pa_mainloop_run(loop, &status);
	pa_context_disconnect(ctx);
	pa_context_unref(ctx);
	pa_mainloop_free(loop);
	return status;
}
