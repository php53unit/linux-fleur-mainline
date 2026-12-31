// SPDX-License-Identifier: GPL-2.0-only
#include <linux/module.h>
#include <linux/device.h>
#include <sound/core.h>
#include <sound/control.h>
#include <linux/string.h>

static struct snd_card *card;
static struct device *parent;
static const char * const normal[] = { "Normal Path", "Sgen" };
static const char * const hp[] = { "Open", "LoudSPK Playback", "Audio Playback", "Test Mode", "HP Impedance" };
static const char * const rcv[] = { "Open", "Mute", "Voice Playback", "Test Mode" };
static const char * const adc_l[] = { "Idle", "AIN0", "Left Preamplifier", "Idle_1" };
static const char * const adc_r[] = { "Idle", "AIN0", "Right Preamplifier", "Idle_1" };
static const char * const pga[] = { "None", "AIN0", "AIN1", "AIN2" };
static const char * const lol[] = { "Open", "Mute", "Playback", "Test Mode" };
static const char * const speaker[] = { "off", "on" };
static const char * const mic[] = { "Idle", "ACC", "DMIC", "DCC", "DCC_ECM_DIFF", "DCC_ECM_SINGLE" };
struct route { const char *name; const char * const *items; unsigned int count, value; };
#define ROUTE(n, t) { n, t, ARRAY_SIZE(t), 0 }
static struct route routes[] = {
 ROUTE("DAC In Mux", normal), ROUTE("AIF Out Mux", normal),
 ROUTE("HPL Mux", hp), ROUTE("HPR Mux", hp), ROUTE("RCV Mux", rcv),
 ROUTE("ADC L Mux", adc_l), ROUTE("ADC R Mux", adc_r),
 ROUTE("PGA L Mux", pga), ROUTE("PGA R Mux", pga), ROUTE("Mic Type Mux", mic), ROUTE("LOL Mux", lol), ROUTE("Speaker Switch", speaker),
 ROUTE("MD1 Voice Route", speaker),
};
static int info(struct snd_kcontrol *ctl, struct snd_ctl_elem_info *i)
{
 struct route *r = &routes[ctl->private_value];
 return snd_ctl_enum_info(i, 1, r->count, r->items);
}
static int get(struct snd_kcontrol *ctl, struct snd_ctl_elem_value *v)
{
 v->value.enumerated.item[0] = routes[ctl->private_value].value; return 0;
}
static int put(struct snd_kcontrol *ctl, struct snd_ctl_elem_value *v)
{
 struct route *r = &routes[ctl->private_value];
 unsigned int n = v->value.enumerated.item[0]; int changed;
 if (n >= r->count) return -EINVAL;
 changed = n != r->value; r->value = n;
 if (changed && !strcmp(r->name, "MD1 Voice Route"))
  pr_info("MIEL_VOICE_ROUTE_%s\n", n ? "ON" : "OFF");
 return changed;
}
static int __init start(void)
{
 struct snd_kcontrol_new ctl = { .iface = SNDRV_CTL_ELEM_IFACE_MIXER,
 .info = info, .get = get, .put = put };
 int ret, i;
 parent = root_device_register("miel-ucm-test");
 if (IS_ERR(parent)) return PTR_ERR(parent);
 ret = snd_card_new(parent, -1, "MielMT6781", THIS_MODULE, 0, &card);
 if (ret < 0) { root_device_unregister(parent); return ret; }
 strscpy(card->driver, "simple-card", sizeof(card->driver));
 strscpy(card->shortname, "Miel MT6781", sizeof(card->shortname));
 strscpy(card->longname, "Miel MT6781", sizeof(card->longname));
 for (i = 0; i < ARRAY_SIZE(routes); i++) {
  struct snd_kcontrol *c;
  ctl.name = routes[i].name; ctl.private_value = i;
  c = snd_ctl_new1(&ctl, NULL);
  if (!c) { ret = -ENOMEM; goto fail; }
  ret = snd_ctl_add(card, c); if (ret < 0) goto fail;
 }
 ret = snd_card_register(card); if (ret < 0) goto fail;
 return 0;
fail:
 snd_card_free(card); root_device_unregister(parent); return ret;
}
static void __exit stop(void) { snd_card_free(card); root_device_unregister(parent); }
module_init(start); module_exit(stop); MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("ALSA UCM test card for Miel");
