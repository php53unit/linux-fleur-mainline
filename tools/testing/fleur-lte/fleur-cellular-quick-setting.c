// SPDX-License-Identifier: GPL-3.0-or-later
/* Управление радио и выбор SIM из шторки Phosh 0.46. */
#include "quick-setting.h"
#include "status-page.h"
#include <gio/gio.h>
#include <string.h>
#include "fleur-sim-policy.h"

#define MM_NAME "org.freedesktop.ModemManager1"
#define MM_PATH "/org/freedesktop/ModemManager1/Modem/0"
#define MM_IFACE MM_NAME ".Modem"
#define SIM_IFACE MM_NAME ".Sim"
#define NM_NAME "org.freedesktop.NetworkManager"
#define NM_PATH "/org/freedesktop/NetworkManager"
#define PROPS "org.freedesktop.DBus.Properties"

typedef struct {
  PhoshQuickSetting parent;
  PhoshStatusIcon *icon;
  GDBusConnection *bus;
  GDBusProxy *modem, *nm, *sim;
  char *sim_path;
  GtkWidget *rows[2], *names[2], *message;
  char *last_name[2], *names_file;
  GKeyFile *operators;
  guint timer;
  gboolean requesting;
  guint pending_slot;
  gint64 deadline;
  const char *problem;
} FleurCellularQuickSetting;

typedef struct {
  PhoshQuickSettingClass parent;
} FleurCellularQuickSettingClass;

G_DEFINE_TYPE (FleurCellularQuickSetting, fleur_cellular_quick_setting, PHOSH_TYPE_QUICK_SETTING)

static GVariant *
property (GDBusProxy *proxy, const char *name)
{
  g_autofree char *owner = proxy ? g_dbus_proxy_get_name_owner (proxy) : NULL;
  if (!owner)
    return NULL;
  return g_dbus_proxy_get_cached_property (proxy, name);
}

static guint
array_size (GDBusProxy *proxy, const char *name)
{
  g_autoptr (GVariant) v = property (proxy, name);
  return v && g_variant_is_of_type (v, G_VARIANT_TYPE_ARRAY) ? g_variant_n_children (v) : 0;
}

static gint
number (GDBusProxy *proxy, const char *name, gboolean signed_value)
{
  g_autoptr (GVariant) v = property (proxy, name);
  if (!v)
    return 0;
  if (signed_value && g_variant_is_of_type (v, G_VARIANT_TYPE_INT32))
    return g_variant_get_int32 (v);
  if (!signed_value && g_variant_is_of_type (v, G_VARIANT_TYPE_UINT32))
    return g_variant_get_uint32 (v);
  return 0;
}

static gboolean
has_modem (FleurCellularQuickSetting *self)
{
  g_autoptr (GVariant) v = property (self->modem, "Plugin");
  return v && g_variant_is_of_type (v, G_VARIANT_TYPE_STRING) &&
         g_str_equal (g_variant_get_string (v, NULL), "fleur-ccci");
}

static const char *slot_keys[] = { "slot1", "slot2" };
static const char *slot_labels[] = { "SIM 1", "SIM 2" };

static void
load_names (FleurCellularQuickSetting *self)
{
  g_autoptr (GKeyFile) saved = g_key_file_new ();

  self->operators = g_key_file_new ();
  g_key_file_load_from_file (self->operators, "/usr/local/share/fleur-phosh/operators.ini",
                             G_KEY_FILE_NONE, NULL);
  self->names_file = g_build_filename (g_get_user_state_dir (), "fleur-lte", "sim-operators.ini", NULL);
  if (!g_key_file_load_from_file (saved, self->names_file, G_KEY_FILE_NONE, NULL))
    return;
  for (guint i = 0; i < 2; i++) {
    g_autofree char *name = g_key_file_get_string (saved, "Operators", slot_keys[i], NULL);
    if (name && *g_strstrip (name) && g_utf8_strlen (name, -1) <= 64 && !strpbrk (name, "\r\n"))
      self->last_name[i] = g_steal_pointer (&name);
  }
}

static void
remember_name (FleurCellularQuickSetting *self, guint index, const char *name)
{
  g_autoptr (GKeyFile) saved = NULL;
  g_autofree char *directory = NULL, *contents = NULL;

  /* CCCI очищает OperatorName неактивного слота. Пустое значение не стирает имя. */
  if (g_strcmp0 (self->last_name[index], name) == 0)
    return;
  g_free (self->last_name[index]);
  self->last_name[index] = g_strdup (name);
  saved = g_key_file_new ();
  for (guint i = 0; i < 2; i++)
    if (self->last_name[i])
      g_key_file_set_string (saved, "Operators", slot_keys[i], self->last_name[i]);

  directory = g_path_get_dirname (self->names_file);
  contents = g_key_file_to_data (saved, NULL, NULL);
  if (g_mkdir_with_parents (directory, 0700) != 0 ||
      !g_file_set_contents_full (self->names_file, contents, -1,
                                 G_FILE_SET_CONTENTS_CONSISTENT, 0600, NULL))
    g_warning ("Не удалось сохранить названия операторов");
}

static const char *
slot_name (FleurCellularQuickSetting *self, guint index)
{
  return self->last_name[index] ? self->last_name[index] : slot_labels[index];
}

static void proxy_ready (GObject *source, GAsyncResult *result, gpointer data);

static char *
selected_operator (FleurCellularQuickSetting *self, gint slot)
{
  g_autoptr (GVariant) sim = property (self->modem, "Sim");
  g_autoptr (GVariant) slots = property (self->modem, "SimSlots");
  g_autoptr (GVariant) active = NULL, name = NULL;
  const char *path = NULL;

  /* Во время переключения путь SIM и номер слота могут обновиться раздельно. */
  if ((slot == 1 || slot == 2) && slots && sim &&
      g_variant_is_of_type (slots, G_VARIANT_TYPE ("ao")) &&
      g_variant_is_of_type (sim, G_VARIANT_TYPE_OBJECT_PATH) &&
      g_variant_n_children (slots) >= (gsize) slot) {
    g_variant_get_child (slots, slot - 1, "&o", &path);
    if (g_str_equal (path, "/") || !g_str_equal (path, g_variant_get_string (sim, NULL)))
      path = NULL;
  }

  if (g_strcmp0 (self->sim_path, path) != 0) {
    g_clear_object (&self->sim);
    g_free (self->sim_path);
    self->sim_path = g_strdup (path);
    if (path)
      g_dbus_proxy_new_for_bus (G_BUS_TYPE_SYSTEM, G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START,
        NULL, MM_NAME, path, SIM_IFACE, NULL, proxy_ready, g_object_ref (self));
  }

  active = property (self->sim, "Active");
  name = property (self->sim, "OperatorName");
  if (!active || !g_variant_is_of_type (active, G_VARIANT_TYPE_BOOLEAN) ||
      !g_variant_get_boolean (active) || !name || !g_variant_is_of_type (name, G_VARIANT_TYPE_STRING))
    return NULL;
  g_autofree char *text = g_variant_dup_string (name, NULL);
  g_strstrip (text);
  if (!*text || g_utf8_strlen (text, -1) > 64 || strpbrk (text, "\r\n"))
    return NULL;
  /* Некоторые сети возвращают MCC + MNC даже в текстовом режиме COPS. */
  if (strspn (text, "0123456789") == strlen (text))
    return g_key_file_get_string (self->operators, "Networks", text, NULL);
  return g_steal_pointer (&text);
}


static void
render (FleurCellularQuickSetting *self)
{
  gboolean valid = has_modem (self);
  gint slot = valid ? number (self->modem, "PrimarySimSlot", FALSE) : 0;
  gint state = valid ? number (self->modem, "State", TRUE) : 0;
  guint slots = valid ? array_size (self->modem, "SimSlots") : 0;
  guint bearers = valid ? array_size (self->modem, "Bearers") : 0;
  g_autoptr (GVariant) enabled = property (self->nm, "WwanEnabled");
  gboolean on = enabled && g_variant_is_of_type (enabled, G_VARIANT_TYPE_BOOLEAN) &&
                g_variant_get_boolean (enabled);
  g_autoptr (GVariant) signal = property (self->modem, "SignalQuality");
  guint quality = 0;
  gboolean recent = FALSE;
  const char *icon_name = "network-cellular-disabled-symbolic";
  g_autofree char *operator_name = selected_operator (self, slot);
  const char *label = (slot == 1 || slot == 2) ? slot_name (self, slot - 1) : "SIM";
  if (on && state >= 6 && operator_name && *operator_name) {
    label = operator_name;
    if (state >= 8 && (slot == 1 || slot == 2))
      remember_name (self, slot - 1, operator_name);
  }
  const char *message = "Выберите SIM для сотовой связи.";
  g_autofree char *status = NULL;

  if (self->pending_slot && slot == (gint) self->pending_slot) {
    self->pending_slot = 0;
    self->requesting = FALSE;
    self->problem = NULL;
  } else if (self->pending_slot && g_get_monotonic_time () > self->deadline) {
    self->pending_slot = 0;
    self->requesting = FALSE;
    self->problem = "Модем не подтвердил выбор SIM.";
  }
  if (!valid) {
    if (g_file_get_contents ("/run/fleur-cellular-status", &status, NULL, NULL)) {
      if (g_str_has_prefix (status, "starting"))
        label = "GSM…";
      else if (g_str_has_prefix (status, "missing"))
        label = "Нет данных MD1";
      else if (g_str_has_prefix (status, "failed"))
        label = "Ошибка запуска MD1";
      else
        label = "GSM";
    } else
      label = "GSM";
    message = "Нажмите GSM для запуска модема.";
  } else if (!on || state == 3)
    message = "Включите сотовую связь, чтобы выбрать SIM.";
  else if (bearers || state >= 9)
    message = "Сначала выключите мобильные данные.";
  else if (self->requesting)
    message = "Переключение SIM…";
  else if (slots != 2)
    message = "Модем не подтвердил наличие двух слотов.";

  if (valid && on && state >= 6) {
    if (signal && g_variant_is_of_type (signal, G_VARIANT_TYPE ("(ub)")))
      g_variant_get (signal, "(ub)", &quality, &recent);
    if (!recent) quality = 0;
    icon_name = quality > 80 ? "network-cellular-signal-excellent-symbolic" :
                quality > 55 ? "network-cellular-signal-good-symbolic" :
                quality > 30 ? "network-cellular-signal-ok-symbolic" :
                quality > 5 ? "network-cellular-signal-weak-symbolic" :
                              "network-cellular-signal-none-symbolic";
  }
  g_object_set (self->icon, "icon-name", icon_name, NULL);
  phosh_status_icon_set_info (self->icon, label);
  g_object_set (self, "active", valid && on, NULL);
  gtk_label_set_text (GTK_LABEL (self->message), self->problem ? self->problem : message);
  for (guint i = 0; i < 2; i++) {
    GtkWidget *button = self->rows[i];
    const char *name = slot_name (self, i);
    g_autofree char *distinct = NULL;
    if (self->last_name[i] && g_strcmp0 (self->last_name[0], self->last_name[1]) == 0) {
      distinct = g_strdup_printf ("%s (%u)", name, i + 1);
      name = distinct;
    }
    gtk_label_set_text (GTK_LABEL (self->names[i]), name);
    gtk_button_set_label (GTK_BUTTON (button), slot == (gint) i + 1 ? "Выбрана" : "Выбрать");
    gtk_widget_set_sensitive (button, valid && on && slot != (gint) i + 1 &&
      fleur_sim_can_select (slot, state, slots, bearers, self->requesting));
  }
}

static gboolean
tick (gpointer data)
{
  render (data);
  return G_SOURCE_CONTINUE;
}

static void
changed (GDBusProxy *proxy, GVariant *props, const char *const *invalidated, gpointer data)
{
  render (data);
}

static void
on_show_status (FleurCellularQuickSetting *self, gpointer data)
{
  /* После восстановления доступа прошлый отказ не описывает текущее состояние. */
  if (!self->requesting)
    self->problem = NULL;
  render (self);
}

static const char *
operation_error (GError *error, gboolean selecting)
{
  g_autofree char *name = g_dbus_error_get_remote_error (error);

  if (g_error_matches (error, G_DBUS_ERROR, G_DBUS_ERROR_ACCESS_DENIED) ||
      g_strcmp0 (name, MM_NAME ".Error.Core.Unauthorized") == 0)
    return selecting ? "Нет разрешения на выбор SIM." : "Нет разрешения на управление радио.";
  if (g_strcmp0 (name, MM_NAME ".Error.Core.InProgress") == 0)
    return "Модем занят. Повторите попытку позже.";
  return selecting ? "Модем не подтвердил выбор SIM." : "Не удалось изменить состояние радио.";
}

static void
operation_done (GObject *source, GAsyncResult *result, gpointer data)
{
  FleurCellularQuickSetting *self = data;
  g_autoptr (GError) error = NULL;
  g_autoptr (GVariant) reply = g_dbus_proxy_call_finish (G_DBUS_PROXY (source), result, &error);
  if (!reply) {
    self->pending_slot = 0;
    self->requesting = FALSE;
    self->problem = operation_error (error, source == G_OBJECT (self->modem));
  } else if (!self->pending_slot) {
    self->requesting = FALSE;
    self->problem = NULL;
  }
  render (self);
  g_object_unref (self);
}

static void
select_slot (GtkButton *button, FleurCellularQuickSetting *self)
{
  guint slot = GPOINTER_TO_UINT (g_object_get_data (G_OBJECT (button), "slot"));
  render (self);
  if (!gtk_widget_get_sensitive (GTK_WIDGET (button)) || !has_modem (self))
    return;
  self->requesting = TRUE;
  self->pending_slot = slot;
  self->deadline = g_get_monotonic_time () + 90 * G_TIME_SPAN_SECOND;
  self->problem = NULL;
  render (self);
  g_dbus_proxy_call (self->modem, "SetPrimarySimSlot", g_variant_new ("(u)", slot),
                     G_DBUS_CALL_FLAGS_NO_AUTO_START, 90000, NULL, operation_done, g_object_ref (self));
}

static void
start_done (GObject *source, GAsyncResult *result, gpointer data)
{
  FleurCellularQuickSetting *self = data;
  g_autoptr (GError) error = NULL;
  g_autoptr (GVariant) reply = g_dbus_connection_call_finish (G_DBUS_CONNECTION (source), result, &error);
  self->requesting = FALSE;
  self->problem = reply ? NULL : "Запуск Cellular недоступен.";
  render (self);
  g_object_unref (self);
}

static void
clicked (FleurCellularQuickSetting *self)
{
  if (self->requesting || !self->bus)
    return;
  self->problem = NULL;
  if (!has_modem (self)) {
    self->requesting = TRUE;
    g_dbus_connection_call (self->bus, "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
      "org.freedesktop.systemd1.Manager", "StartUnit",
      g_variant_new ("(ss)", "fleur-cellular-start.service", "replace"),
      G_VARIANT_TYPE ("(o)"), G_DBUS_CALL_FLAGS_NONE, 10000, NULL, start_done, g_object_ref (self));
    return;
  }
  g_autoptr (GVariant) enabled = property (self->nm, "WwanEnabled");
  if (!enabled || !g_variant_is_of_type (enabled, G_VARIANT_TYPE_BOOLEAN)) {
    self->problem = "NetworkManager недоступен.";
    render (self);
    return;
  }
  self->requesting = TRUE;
  g_dbus_proxy_call (self->nm, PROPS ".Set",
    g_variant_new ("(ssv)", NM_NAME, "WwanEnabled", g_variant_new_boolean (!g_variant_get_boolean (enabled))),
    G_DBUS_CALL_FLAGS_NO_AUTO_START, 15000, NULL, operation_done, g_object_ref (self));
}

static void
proxy_ready (GObject *source, GAsyncResult *result, gpointer data)
{
  FleurCellularQuickSetting *self = data;
  GDBusProxy *proxy = g_dbus_proxy_new_for_bus_finish (result, NULL);
  if (proxy) {
    if (g_str_equal (g_dbus_proxy_get_interface_name (proxy), MM_IFACE))
      self->modem = proxy;
    else if (g_str_equal (g_dbus_proxy_get_interface_name (proxy), SIM_IFACE)) {
      /* Запоздалый ответ прежней SIM не должен заменить текущую подпись. */
      if (g_strcmp0 (g_dbus_proxy_get_object_path (proxy), self->sim_path) != 0) {
        g_object_unref (proxy);
        g_object_unref (self);
        return;
      }
      g_clear_object (&self->sim);
      self->sim = proxy;
    } else
      self->nm = proxy;
    g_signal_connect_object (proxy, "g-properties-changed", G_CALLBACK (changed), self, 0);
    g_signal_connect_object (proxy, "notify::g-name-owner", G_CALLBACK (render), self, G_CONNECT_SWAPPED);
  }
  render (self);
  g_object_unref (self);
}

static void
dispose (GObject *object)
{
  FleurCellularQuickSetting *self = (FleurCellularQuickSetting *) object;
  if (self->timer) {
    g_source_remove (self->timer);
    self->timer = 0;
  }
  g_clear_object (&self->sim);
  g_clear_pointer (&self->sim_path, g_free);
  g_clear_pointer (&self->operators, g_key_file_unref);
  g_clear_pointer (&self->names_file, g_free);
  for (guint i = 0; i < 2; i++)
    g_clear_pointer (&self->last_name[i], g_free);
  g_clear_object (&self->modem);
  g_clear_object (&self->nm);
  g_clear_object (&self->bus);
  G_OBJECT_CLASS (fleur_cellular_quick_setting_parent_class)->dispose (object);
}

static void
fleur_cellular_quick_setting_class_init (FleurCellularQuickSettingClass *klass)
{
  G_OBJECT_CLASS (klass)->dispose = dispose;
}

static void
fleur_cellular_quick_setting_init (FleurCellularQuickSetting *self)
{
  GtkWidget *box = gtk_box_new (GTK_ORIENTATION_VERTICAL, 8);
  PhoshStatusPage *page = g_object_new (PHOSH_TYPE_STATUS_PAGE, "title", "SIM-карты", NULL);
  GtkWidget *list = gtk_box_new (GTK_ORIENTATION_VERTICAL, 4);
  load_names (self);
  gtk_widget_set_margin_start (box, 12);
  gtk_widget_set_margin_end (box, 12);
  gtk_widget_set_margin_bottom (box, 12);
  gtk_box_pack_start (GTK_BOX (box), list, FALSE, FALSE, 0);
  for (guint i = 0; i < 2; i++) {
    GtkWidget *row = gtk_box_new (GTK_ORIENTATION_HORIZONTAL, 8);
    GtkWidget *label = gtk_label_new (NULL);
    self->names[i] = label;
    gtk_label_set_ellipsize (GTK_LABEL (label), PANGO_ELLIPSIZE_MIDDLE);
    gtk_label_set_xalign (GTK_LABEL (label), 0);
    self->rows[i] = gtk_button_new_with_label ("Выбрать");
    gtk_widget_set_hexpand (label, TRUE);
    gtk_label_set_mnemonic_widget (GTK_LABEL (label), self->rows[i]);
    gtk_box_pack_start (GTK_BOX (row), label, TRUE, TRUE, 0);
    gtk_box_pack_end (GTK_BOX (row), self->rows[i], FALSE, FALSE, 0);
    gtk_box_pack_start (GTK_BOX (list), row, FALSE, FALSE, 0);
    g_object_set_data (G_OBJECT (self->rows[i]), "slot", GUINT_TO_POINTER (i + 1));
    g_signal_connect_object (self->rows[i], "clicked", G_CALLBACK (select_slot), self, 0);
  }
  self->message = gtk_label_new ("");
  gtk_label_set_xalign (GTK_LABEL (self->message), 0);
  gtk_label_set_line_wrap (GTK_LABEL (self->message), TRUE);
  gtk_box_pack_start (GTK_BOX (box), self->message, FALSE, FALSE, 0);
  gtk_widget_show_all (box);
  g_object_set (page, "content", box, NULL);
  /* Phosh добавляет страницу в шторку без вызова show. */
  gtk_widget_show (GTK_WIDGET (page));
  self->icon = g_object_new (PHOSH_TYPE_STATUS_ICON, "visible", TRUE,
    "icon-name", "network-cellular-signal-good-symbolic", "info", "SIM", NULL);
  g_object_set (self, "status-icon", self->icon, "status-page", page, NULL);
  g_signal_connect (self, "clicked", G_CALLBACK (clicked), NULL);
  g_signal_connect (self, "show-status", G_CALLBACK (on_show_status), NULL);
  self->bus = g_bus_get_sync (G_BUS_TYPE_SYSTEM, NULL, NULL);
  g_dbus_proxy_new_for_bus (G_BUS_TYPE_SYSTEM, G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START, NULL,
    MM_NAME, MM_PATH, MM_IFACE, NULL, proxy_ready, g_object_ref (self));
  g_dbus_proxy_new_for_bus (G_BUS_TYPE_SYSTEM, G_DBUS_PROXY_FLAGS_DO_NOT_AUTO_START, NULL,
    NM_NAME, NM_PATH, NM_NAME, NULL, proxy_ready, g_object_ref (self));
  render (self);
  self->timer = g_timeout_add_seconds (1, tick, self);
}

void
g_io_module_load (GIOModule *module)
{
  g_type_module_use (G_TYPE_MODULE (module));
  g_io_extension_point_implement ("phosh-quick-setting-widget",
    fleur_cellular_quick_setting_get_type (), "fleur-cellular", 10);
}

void g_io_module_unload (GIOModule *module) { }

char **
g_io_phosh_plugin_fleur_cellular_quick_setting_query (void)
{
  char *points[] = { "phosh-quick-setting-widget", NULL };
  return g_strdupv (points);
}
