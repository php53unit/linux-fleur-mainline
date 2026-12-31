/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Проверка виджетов Phosh 0.46 с моделью модема на частной шине. */
#include <gtk/gtk.h>
#include <assert.h>
#include <sys/stat.h>
#include <string.h>
#include "quick-setting.h"

/* Плитка не использует пустую страницу, для которой в Phosh нужен gmobile. */
GType phosh_status_page_placeholder_get_type (void) { return GTK_TYPE_BIN; }

/* Включаем код плитки, чтобы проверить и её обработчики. */
#include "fleur-cellular-quick-setting.c"

/* У обоих плагинов одинаковые имена точек входа GIO. */
#define g_io_module_load data_module_load
#define g_io_module_unload data_module_unload
#include "fleur-data-quick-setting.c"
#undef g_io_module_load
#undef g_io_module_unload

static guint slot = 1, calls = 0, bearers = 0;
static const char *reject;
static const char *sim_paths[] = { "/sim/1", "/sim/2" };
static const char *names[] = { "MTS 5G", "МегаФон" };
static GDBusConnection *bus;
static const char *xml =
  "<node><interface name='org.freedesktop.ModemManager1.Modem'>"
  "<property name='Plugin' type='s' access='read'/><property name='PrimarySimSlot' type='u' access='read'/>"
  "<property name='Sim' type='o' access='read'/>"
  "<property name='State' type='i' access='read'/><property name='SimSlots' type='ao' access='read'/>"
  "<property name='FleurRestoringData' type='b' access='read'/>"
  "<property name='Bearers' type='ao' access='read'/>"
  "<method name='SetPrimarySimSlot'><arg type='u' direction='in'/></method></interface>"
  "<interface name='org.freedesktop.NetworkManager'><property name='WwanEnabled' type='b' access='read'/></interface>"
  "<interface name='org.freedesktop.ModemManager1.Sim'>"
  "<property name='Active' type='b' access='read'/><property name='OperatorName' type='s' access='read'/>"
  "</interface></node>";

static GVariant *
getprop (GDBusConnection *c, const gchar *sender, const gchar *path, const gchar *iface,
         const gchar *prop, GError **e, gpointer d)
{
  if (!strcmp (prop, "Plugin")) return g_variant_new_string ("fleur-ccci");
  if (!strcmp (prop, "PrimarySimSlot")) return g_variant_new_uint32 (slot);
  if (!strcmp (prop, "FleurRestoringData")) return g_variant_new_boolean (FALSE);
  if (!strcmp (prop, "State")) return g_variant_new_int32 (8);
  if (!strcmp (prop, "WwanEnabled")) return g_variant_new_boolean (TRUE);
  if (!strcmp (prop, "Sim")) return g_variant_new_object_path (sim_paths[slot - 1]);
  if (!strcmp (prop, "SimSlots")) return g_variant_new_objv (sim_paths, 2);
  if (!strcmp (prop, "Active")) return g_variant_new_boolean (!strcmp (path, sim_paths[slot - 1]));
  if (!strcmp (prop, "OperatorName")) return g_variant_new_string (g_str_equal (path, sim_paths[1]) ? "25002" : names[0]);
  if (!strcmp (prop, "Bearers")) return g_variant_new_objv ((const char *[]) { "/bearer" }, bearers);
  return NULL;
}

static void
emit_changed (const char *path, const char *iface, const char *name, GVariant *v)
{
  GVariantBuilder b;
  g_variant_builder_init (&b, G_VARIANT_TYPE ("a{sv}"));
  g_variant_builder_add (&b, "{sv}", name, v);
  g_dbus_connection_emit_signal (bus, NULL, path, PROPS, "PropertiesChanged",
                                 g_variant_new ("(sa{sv}as)", iface, &b, NULL), NULL);
}

static void
emit_prop (const char *name, GVariant *v)
{
  emit_changed (MM_PATH, MM_IFACE, name, v);
}

static void
expect_label (FleurCellularQuickSetting *tile, const char *expected)
{
  GObject *label = gtk_widget_get_template_child (GTK_WIDGET (tile), PHOSH_TYPE_QUICK_SETTING, "label");
  assert (GTK_IS_LABEL (label));
  assert (g_strcmp0 (gtk_label_get_text (GTK_LABEL (label)), expected) == 0);
  assert (gtk_widget_get_allocated_width (GTK_WIDGET (tile)) == 160);
}

static void
expect_data (FleurData *tile, const char *text, gboolean active)
{
  GObject *label = gtk_widget_get_template_child (GTK_WIDGET (tile), PHOSH_TYPE_QUICK_SETTING, "label");
  assert (g_strcmp0 (gtk_label_get_text (GTK_LABEL (label)), text) == 0);
  assert (gtk_widget_get_allocated_width (GTK_WIDGET (tile)) == 160);
  assert (!pango_layout_is_ellipsized (gtk_label_get_layout (GTK_LABEL (label))));
  assert (phosh_quick_setting_get_active (PHOSH_QUICK_SETTING (tile)) == active);
  assert (gtk_widget_get_sensitive (GTK_WIDGET (tile)) == !g_str_equal (text, "Подключение…"));
}

static void
expect_rows (FleurCellularQuickSetting *tile, const char *first, const char *second)
{
  assert (g_strcmp0 (gtk_label_get_text (GTK_LABEL (tile->names[0])), first) == 0);
  assert (g_strcmp0 (gtk_label_get_text (GTK_LABEL (tile->names[1])), second) == 0);
}

static void
method (GDBusConnection *c, const gchar *sender, const gchar *path, const gchar *iface,
        const gchar *name, GVariant *args, GDBusMethodInvocation *inv, gpointer d)
{
  guint target;
  g_variant_get (args, "(u)", &target);
  calls++;
  if (reject) {
    g_dbus_method_invocation_return_dbus_error (inv, reject, "Rejected");
    return;
  }
  slot = target;
  emit_prop ("PrimarySimSlot", g_variant_new_uint32 (slot));
  g_dbus_method_invocation_return_value (inv, g_variant_new ("()"));
}

static void
pump (void)
{
  for (int i = 0; i < 45; i++) {
    while (g_main_context_iteration (NULL, FALSE)) {}
    g_usleep (10000);
  }
}

int
main (int argc, char **argv)
{
  gtk_init (&argc, &argv);
  GtkIconTheme *theme = gtk_icon_theme_get_default ();
  gtk_icon_theme_add_resource_path (theme, "/mobi/phosh/icons");
  assert (gtk_icon_theme_has_icon (theme, "mobile-data-symbolic"));
  assert (gtk_icon_theme_has_icon (theme, "mobile-data-disabled-symbolic"));
  bus = g_bus_get_sync (G_BUS_TYPE_SYSTEM, NULL, NULL);
  assert (bus);
  for (int i = 0; i < 2; i++) {
    const char *name = i ? NM_NAME : MM_NAME;
    GVariant *r = g_dbus_connection_call_sync (bus, "org.freedesktop.DBus", "/org/freedesktop/DBus",
      "org.freedesktop.DBus", "RequestName", g_variant_new ("(su)", name, 0), NULL, 0, 3000, NULL, NULL);
    assert (r);
    g_variant_unref (r);
  }
  GDBusNodeInfo *info = g_dbus_node_info_new_for_xml (xml, NULL);
  static const GDBusInterfaceVTable vt = { method, getprop, NULL };
  assert (g_dbus_connection_register_object (bus, MM_PATH, info->interfaces[0], &vt, NULL, NULL, NULL));
  assert (g_dbus_connection_register_object (bus, NM_PATH, info->interfaces[1], &vt, NULL, NULL, NULL));
  for (guint i = 0; i < 2; i++)
    assert (g_dbus_connection_register_object (bus, sim_paths[i], info->interfaces[2], &vt, NULL, NULL, NULL));
  FleurCellularQuickSetting *tile = g_object_ref_sink (g_object_new (fleur_cellular_quick_setting_get_type (), NULL));
  pump ();
  assert (has_modem (tile));
  g_key_file_set_string (tile->operators, "Networks", "25002", names[1]);
  expect_rows (tile, names[0], "SIM 2");
  GtkWidget *preview_window = gtk_offscreen_window_new ();
  gtk_window_set_default_size (GTK_WINDOW (preview_window), 160, 52);
  gtk_container_add (GTK_CONTAINER (preview_window), GTK_WIDGET (tile));
  g_object_set (tile, "can-show-status", TRUE, NULL);
  gtk_widget_show_all (preview_window);
  pump ();
  FleurData *data = g_object_new (fleur_data_get_type (), NULL);
  GtkWidget *data_win = gtk_offscreen_window_new ();
  gtk_window_set_default_size (GTK_WINDOW (data_win), 160, 52);
  gtk_container_add (GTK_CONTAINER (data_win), GTK_WIDGET (data));
  /* show_all принудительно открывает стрелку даже у плитки без страницы. */
  phosh_quick_setting_set_can_show_status (PHOSH_QUICK_SETTING (data), TRUE);
  gtk_widget_show (data_win);
  pump ();
  assert (data->slot == 1);
  expect_data (data, "Модем выкл", FALSE);
  emit_prop ("FleurRestoringData", g_variant_new_boolean (TRUE));
  pump ();
  expect_data (data, "Подключение…", FALSE);
  emit_prop ("FleurRestoringData", g_variant_new_boolean (FALSE));
  pump ();
  expect_data (data, "Модем выкл", FALSE);
  expect_label (tile, names[0]);
  emit_changed (sim_paths[0], SIM_IFACE, "OperatorName", g_variant_new_string ("   "));
  pump ();
  expect_label (tile, names[0]);
  expect_rows (tile, names[0], "SIM 2");
  const char *long_name = "Очень длинное имя оператора для проверки узкой плитки";
  emit_changed (sim_paths[0], SIM_IFACE, "OperatorName", g_variant_new_string (long_name));
  pump ();
  expect_label (tile, long_name);
  GObject *label = gtk_widget_get_template_child (GTK_WIDGET (tile), PHOSH_TYPE_QUICK_SETTING, "label");
  assert (pango_layout_is_ellipsized (gtk_label_get_layout (GTK_LABEL (label))));
  assert (!gtk_widget_get_sensitive (tile->rows[0]));
  assert (gtk_widget_get_sensitive (tile->rows[1]));

  GObject *page = NULL;
  g_object_get (tile, "status-page", &page, NULL);
  assert (gtk_widget_get_visible (GTK_WIDGET (page)));
  GtkWidget *win = gtk_offscreen_window_new ();
  gtk_window_set_default_size (GTK_WINDOW (win), 320, 240);
  gtk_container_add (GTK_CONTAINER (win), GTK_WIDGET (page));
  gtk_widget_show_all (win);
  pump ();
  GdkPixbuf *pix = gtk_offscreen_window_get_pixbuf (GTK_OFFSCREEN_WINDOW (win));
  assert (pix && gdk_pixbuf_get_width (pix) == 320);
  g_object_unref (pix);
  assert (pango_layout_is_ellipsized (gtk_label_get_layout (GTK_LABEL (tile->names[0]))));
  emit_changed (sim_paths[0], SIM_IFACE, "OperatorName", g_variant_new_string (names[0]));
  pump ();
  expect_rows (tile, names[0], "SIM 2");

  gtk_button_clicked (GTK_BUTTON (tile->rows[1]));
  pump ();
  assert (calls == 1 && slot == 2 && gtk_widget_get_sensitive (tile->rows[0]));
  /* Номер сменился, но ещё нет объекта второй SIM. */
  expect_label (tile, "SIM 2");
  expect_rows (tile, names[0], "SIM 2");
  emit_prop ("Sim", g_variant_new_object_path (sim_paths[1]));
  pump ();
  expect_label (tile, names[1]);
  expect_rows (tile, names[0], names[1]);
  emit_changed (sim_paths[1], SIM_IFACE, "OperatorName", g_variant_new_string (names[0]));
  pump ();
  expect_rows (tile, "MTS 5G (1)", "MTS 5G (2)");
  emit_changed (sim_paths[1], SIM_IFACE, "OperatorName", g_variant_new_string ("25002"));
  pump ();
  expect_rows (tile, names[0], names[1]);
  emit_changed (sim_paths[0], SIM_IFACE, "OperatorName", g_variant_new_string ("Старая SIM"));
  pump ();
  expect_label (tile, names[1]);
  emit_changed (sim_paths[1], SIM_IFACE, "Active", g_variant_new_boolean (FALSE));
  pump ();
  expect_label (tile, names[1]);
  expect_rows (tile, names[0], names[1]);
  emit_changed (sim_paths[1], SIM_IFACE, "Active", g_variant_new_boolean (TRUE));
  pump ();
  expect_label (tile, names[1]);
  emit_prop ("State", g_variant_new_int32 (7));
  emit_changed (sim_paths[1], SIM_IFACE, "OperatorName", g_variant_new_string (""));
  pump ();
  expect_label (tile, names[1]);
  expect_rows (tile, names[0], names[1]);
  emit_prop ("State", g_variant_new_int32 (8));
  emit_changed (sim_paths[1], SIM_IFACE, "OperatorName", g_variant_new_string ("25002"));
  pump ();
  const char *cases[][2] = {
    { "org.freedesktop.DBus.Error.AccessDenied", "Нет разрешения на выбор SIM." },
    { MM_NAME ".Error.Core.Unauthorized", "Нет разрешения на выбор SIM." },
    { MM_NAME ".Error.Core.InProgress", "Модем занят. Повторите попытку позже." },
    { MM_NAME ".Error.Core.Failed", "Модем не подтвердил выбор SIM." },
  };
  for (guint i = 0; i < G_N_ELEMENTS (cases); i++) {
    reject = cases[i][0];
    gtk_button_clicked (GTK_BUTTON (tile->rows[0]));
    pump ();
    assert (calls == i + 2 && slot == 2 && !tile->requesting);
    expect_label (tile, names[1]);
    assert (g_strcmp0 (gtk_label_get_text (GTK_LABEL (tile->message)), cases[i][1]) == 0);
    g_signal_emit_by_name (tile, "show-status");
    assert (!tile->problem && gtk_widget_get_sensitive (tile->rows[0]));
  }
  assert (data->slot == 2);
  expect_data (data, "Модем выкл", FALSE);
  g_autofree char *log = g_build_filename (g_get_user_state_dir (), "manual", NULL);
  assert (!g_file_test (log, G_FILE_TEST_EXISTS));
  g_signal_emit_by_name (data, "clicked");
  assert (data->busy && !gtk_widget_get_sensitive (GTK_WIDGET (data)));
  g_signal_emit_by_name (data, "clicked");
  pump ();
  expect_data (data, "Нет LTE", FALSE);
  g_clear_handle_id (&data->reset_message, g_source_remove);
  clear_message (data);
  pump ();
  expect_data (data, "Модем выкл", FALSE);
  g_signal_emit_by_name (data, "clicked");
  pump ();
  /* Окончание команды само по себе не подтверждает соединение. */
  expect_data (data, "Модем выкл", FALSE);
  bearers = 1;
  emit_prop ("Bearers", g_variant_new_objv ((const char *[]) { "/bearer" }, 1));
  pump ();
  assert (!gtk_widget_get_sensitive (tile->rows[0]));
  gtk_button_clicked (GTK_BUTTON (tile->rows[0]));
  pump ();
  assert (calls == 1 + G_N_ELEMENTS (cases));
  expect_data (data, "Модем выкл", FALSE);
  emit_prop ("FleurRestoringData", g_variant_new_boolean (TRUE));
  pump ();
  expect_data (data, "Подключение…", FALSE);
  emit_prop ("State", g_variant_new_int32 (11));
  pump ();
  expect_data (data, "Модем вкл", TRUE);
  emit_prop ("FleurRestoringData", g_variant_new_boolean (FALSE));
  pump ();
  g_signal_emit_by_name (data, "clicked");
  pump ();
  g_autofree char *record = NULL;
  assert (g_file_get_contents (log, &record, NULL, NULL));
  assert (g_strcmp0 (record, "on 2\non 2\noff 2\n") == 0);
  emit_prop ("State", g_variant_new_int32 (8));
  emit_prop ("Bearers", g_variant_new_objv (NULL, 0));
  pump ();
  expect_data (data, "Модем выкл", FALSE);
  gtk_widget_destroy (data_win);
  /* Новая плитка видит оба названия до получения первого события D-Bus. */
  struct stat st;
  assert (stat (tile->names_file, &st) == 0 && (st.st_mode & 0777) == 0600);
  FleurCellularQuickSetting *restored = g_object_ref_sink (
    g_object_new (fleur_cellular_quick_setting_get_type (), NULL));
  expect_rows (restored, names[0], names[1]);
  assert (calls == 1 + G_N_ELEMENTS (cases));
  g_object_unref (restored);
  puts ("Проверены сохранение имён SIM, страница 320 пикселей, выбор SIM, отказ и запрет при передаче данных");
  return 0;
}
