// SPDX-License-Identifier: GPL-3.0-or-later
/* Плитка данных для CCCI. Наличие сохранённого профиля не требуется. */
#include "quick-setting.h"
#include <gio/gio.h>

#define MODEM "org.freedesktop.ModemManager1"
#define MODEM_PATH "/org/freedesktop/ModemManager1/Modem/0"
#ifndef FLEUR_DATA_HELPER
#define FLEUR_DATA_HELPER "/usr/local/lib/fleur-lte/fleur_data.py"
#endif

typedef struct {
  PhoshQuickSetting parent;
  PhoshStatusIcon *icon;
  GDBusProxy *modem;
  gboolean busy;
  guint slot, reset_message;
  const char *message;
} FleurData;

typedef struct {
  PhoshQuickSettingClass parent;
} FleurDataClass;

G_DEFINE_TYPE (FleurData, fleur_data, PHOSH_TYPE_QUICK_SETTING)

static void
render_data (FleurData *self)
{
  g_autofree char *owner = self->modem ? g_dbus_proxy_get_name_owner (self->modem) : NULL;
  g_autoptr (GVariant) plugin = owner ? g_dbus_proxy_get_cached_property (self->modem, "Plugin") : NULL;
  g_autoptr (GVariant) slot = owner ? g_dbus_proxy_get_cached_property (self->modem, "PrimarySimSlot") : NULL;
  g_autoptr (GVariant) state = owner ? g_dbus_proxy_get_cached_property (self->modem, "State") : NULL;
  g_autoptr (GVariant) bearers = owner ? g_dbus_proxy_get_cached_property (self->modem, "Bearers") : NULL;
  g_autoptr (GVariant) restoring = owner ? g_dbus_proxy_get_cached_property (self->modem, "FleurRestoringData") : NULL;
  gboolean ready = plugin && g_variant_is_of_type (plugin, G_VARIANT_TYPE_STRING) &&
    g_str_equal (g_variant_get_string (plugin, NULL), "fleur-ccci") &&
    slot && g_variant_is_of_type (slot, G_VARIANT_TYPE_UINT32) &&
    state && g_variant_is_of_type (state, G_VARIANT_TYPE_INT32) &&
    bearers && g_variant_is_of_type (bearers, G_VARIANT_TYPE ("ao"));
  guint current = ready ? g_variant_get_uint32 (slot) : 0;
  gboolean on = ready && g_variant_get_int32 (state) == 11 && g_variant_n_children (bearers) > 0;

  gboolean pending = ready && !on && restoring &&
    g_variant_is_of_type (restoring, G_VARIANT_TYPE_BOOLEAN) && g_variant_get_boolean (restoring);

  if (self->slot != current || pending)
    self->message = NULL;
  self->slot = current;
  g_object_set (self->icon, "icon-name", on ? "mobile-data-symbolic" : "mobile-data-disabled-symbolic", NULL);
  phosh_status_icon_set_info (self->icon, pending ? "Подключение…" : self->busy ? "Ожидание…" :
                              self->message ? self->message : on ? "Модем вкл" : "Модем выкл");
  phosh_quick_setting_set_active (PHOSH_QUICK_SETTING (self), on);
  gtk_widget_set_sensitive (GTK_WIDGET (self), !self->busy && !pending && (current == 1 || current == 2));
}

static gboolean
clear_message (gpointer data)
{
  FleurData *self = data;
  self->reset_message = 0;
  self->message = NULL;
  render_data (self);
  return G_SOURCE_REMOVE;
}

static void
complete (FleurData *self, int code)
{
  self->busy = FALSE;
  switch (code) {
  case 0: self->message = NULL; break;
  case 2: self->message = "Проверьте SIM"; break;
  case 3: self->message = "Вкл. связь"; break;
  case 4: self->message = "Нет сети"; break;
  case 5: self->message = "Нет LTE"; break;
  default: self->message = "Ошибка сети";
  }
  if (self->message)
    self->reset_message = g_timeout_add_seconds (4, clear_message, self);
  render_data (self);
}

static void
data_finished (GObject *source, GAsyncResult *result, gpointer data)
{
  FleurData *self = data;
  GSubprocess *child = G_SUBPROCESS (source);
  int code = 1;
  if (g_subprocess_wait_finish (child, result, NULL) && g_subprocess_get_if_exited (child))
    code = g_subprocess_get_exit_status (child);
  complete (self, code);
  g_object_unref (self);
}

static void
data_clicked (FleurData *self)
{
  g_autoptr (GSubprocess) child = NULL;
  render_data (self);
  if (!gtk_widget_is_sensitive (GTK_WIDGET (self)))
    return;
  g_clear_handle_id (&self->reset_message, g_source_remove);
  self->message = NULL;
  self->busy = TRUE;
  gboolean on = phosh_quick_setting_get_active (PHOSH_QUICK_SETTING (self));
  render_data (self);
  child = g_subprocess_new (G_SUBPROCESS_FLAGS_STDOUT_SILENCE | G_SUBPROCESS_FLAGS_STDERR_SILENCE,
                            NULL, "/usr/bin/python3", "-EsB", FLEUR_DATA_HELPER,
                            on ? "off" : "on", self->slot == 1 ? "1" : "2", NULL);
  if (!child)
    complete (self, 1);
  else
    g_subprocess_wait_async (child, NULL, data_finished, g_object_ref (self));
}

static void
modem_ready (GObject *source, GAsyncResult *result, gpointer data)
{
  FleurData *self = data;
  self->modem = g_dbus_proxy_new_for_bus_finish (result, NULL);
  if (self->modem) {
    g_signal_connect_object (self->modem, "g-properties-changed", G_CALLBACK (render_data), self, G_CONNECT_SWAPPED);
    g_signal_connect_object (self->modem, "notify::g-name-owner", G_CALLBACK (render_data), self, G_CONNECT_SWAPPED);
  }
  render_data (self);
  g_object_unref (self);
}

static void
data_dispose (GObject *object)
{
  FleurData *self = (FleurData *) object;
  g_clear_handle_id (&self->reset_message, g_source_remove);
  g_clear_object (&self->modem);
  G_OBJECT_CLASS (fleur_data_parent_class)->dispose (object);
}

static void
fleur_data_class_init (FleurDataClass *klass)
{
  G_OBJECT_CLASS (klass)->dispose = data_dispose;
}

static void
fleur_data_init (FleurData *self)
{
  self->icon = g_object_new (PHOSH_TYPE_STATUS_ICON, "visible", TRUE, "icon-size", GTK_ICON_SIZE_MENU, NULL);
  g_object_set (self, "status-icon", self->icon, NULL);
  g_signal_connect (self, "clicked", G_CALLBACK (data_clicked), NULL);
  render_data (self);
  g_dbus_proxy_new_for_bus (G_BUS_TYPE_SYSTEM, G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START,
    NULL, MODEM, MODEM_PATH, MODEM ".Modem", NULL, modem_ready, g_object_ref (self));
}

void
g_io_module_load (GIOModule *module)
{
  g_type_module_use (G_TYPE_MODULE (module));
  g_io_extension_point_implement ("phosh-quick-setting-widget", fleur_data_get_type (), "fleur-data", 10);
}

void g_io_module_unload (GIOModule *module) { }

char **
g_io_phosh_plugin_fleur_data_quick_setting_query (void)
{
  char *points[] = { "phosh-quick-setting-widget", NULL };
  return g_strdupv (points);
}
