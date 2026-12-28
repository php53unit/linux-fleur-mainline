// SPDX-License-Identifier: GPL-3.0-or-later
/* Загружаем настоящий модуль GIO. Вместо дисплея пользователя используем
 * монитор в памяти, которому можно отказать в смене масштаба. */
#include "quick-setting.h"
#include "plugin-shell.h"
#include <handy.h>
#include <stdlib.h>

typedef struct { GtkOffscreenWindow parent; } PhoshTopPanelBg;
typedef struct { GtkOffscreenWindowClass parent; } PhoshTopPanelBgClass;
G_DEFINE_TYPE (PhoshTopPanelBg, phosh_top_panel_bg, GTK_TYPE_OFFSCREEN_WINDOW)
static void phosh_top_panel_bg_init (PhoshTopPanelBg *bg) {}
static void phosh_top_panel_bg_class_init (PhoshTopPanelBgClass *klass) {}

static PhoshMonitor *monitor;
static GObject *shell;
static float actual, pending;
static int attempts;
static gboolean refuse;
static int monitors = 1;

G_DEFINE_TYPE (PhoshMonitor, phosh_monitor, G_TYPE_OBJECT)
static void phosh_monitor_class_init (PhoshMonitorClass *klass)
{
  g_signal_new ("configured", G_TYPE_FROM_CLASS (klass), G_SIGNAL_RUN_LAST,
                0, NULL, NULL, NULL, G_TYPE_NONE, 0);
}
static void phosh_monitor_init (PhoshMonitor *self)
{
  self->width = 1080;
  self->height = 2400;
  self->wl_output_done = TRUE;
}

typedef struct { GObject parent; } TestShell;
typedef struct { GObjectClass parent; } TestShellClass;
G_DEFINE_TYPE (TestShell, test_shell, G_TYPE_OBJECT)
static void get_property (GObject *obj, guint id, GValue *v, GParamSpec *pspec)
{
  g_value_set_int (v, monitors);
}
static void test_shell_class_init (TestShellClass *klass)
{
  GObjectClass *oc = G_OBJECT_CLASS (klass);
  oc->get_property = get_property;
  g_object_class_install_property (oc, 1,
    g_param_spec_int ("n-monitors", "", "", 0, 2, 1, G_PARAM_READABLE));
}
static void test_shell_init (TestShell *self) {}

GType phosh_status_page_placeholder_get_type (void) { return GTK_TYPE_BIN; }
PhoshShell *phosh_shell_get_default (void) { return (PhoshShell *)shell; }
PhoshMonitor *phosh_shell_get_primary_monitor (PhoshShell *s) { return monitor; }
GType phosh_monitor_manager_get_type (void) { return test_shell_get_type (); }
PhoshMonitorManager *phosh_shell_get_monitor_manager (PhoshShell *s)
{
  return (PhoshMonitorManager *)shell;
}
float phosh_monitor_get_fractional_scale (PhoshMonitor *m) { return actual; }
float *phosh_util_calculate_supported_mode_scales (guint32 w, guint32 h, int *n, gboolean fraction)
{
  const float modes[] = {1, 1.25, 1.5, 1.73913, 2, 2.26415, 2.5, 2.72727, 3};
  *n = G_N_ELEMENTS (modes);
  return g_memdup2 (modes, sizeof modes);
}
void phosh_monitor_manager_set_monitor_scale (PhoshMonitorManager *manager, PhoshMonitor *m, double x)
{
  g_assert_true (m == monitor);
  pending = x;
}
void phosh_monitor_manager_apply_monitor_config (PhoshMonitorManager *manager)
{
  attempts++;
}

static void pump (void)
{
  for (int i = 0; i < 90; i++) {
    while (g_main_context_iteration (NULL, FALSE)) {}
    g_usleep (1000);
  }
}
static void confirm (void)
{
  if (!refuse)
    actual = pending;
  g_signal_emit_by_name (monitor, "configured");
  pump ();
}
static void check_label (GtkWidget *tile, const char *expected)
{
  PhoshStatusIcon *icon = phosh_quick_setting_get_status_icon (PHOSH_QUICK_SETTING (tile));
  g_assert_cmpstr (phosh_status_icon_get_info (icon), ==, expected);
}
static void toggle (GtkWidget *tile, float next)
{
  int before = attempts;
  g_signal_emit_by_name (tile, "clicked");
  if (next == 3) {
    /* Повторное касание до готовности фона не запускает второй переход. */
    g_signal_emit_by_name (tile, "clicked");
    if (actual < 2) {
      g_assert_cmpfloat (pending, ==, 2);
      g_assert_cmpint (attempts, ==, before + 1);
      confirm ();
      before++;
    } else {
      pump ();
    }
  }
  g_assert_cmpfloat (pending, ==, next);
  g_assert_cmpint (attempts, ==, before + 1);
  confirm ();
  check_label (tile, actual == 3 ? "300%" : actual == 2 ? "200%" : "150%");
}

static void on_show (GtkWidget *widget, gboolean *shown)
{
  *shown = TRUE;
}

static void screenshot (GtkWidget *window, const char *name)
{
  g_autoptr(GdkPixbuf) pic = gtk_offscreen_window_get_pixbuf (GTK_OFFSCREEN_WINDOW (window));
  g_assert_nonnull (pic);
  g_assert_true (gdk_pixbuf_save (pic, name, "png", NULL, NULL));
}

int run_test (int percent)
{
  gtk_init (NULL, NULL);
  hdy_init ();
  monitor = g_object_new (PHOSH_TYPE_MONITOR, NULL);
  shell = g_object_new (test_shell_get_type (), NULL);
  actual = percent / 100.0;
  GIOExtensionPoint *ep = g_io_extension_point_register ("phosh-quick-setting-widget");
  g_io_extension_point_set_required_type (ep, GTK_TYPE_WIDGET);
  g_io_modules_scan_all_in_directory ("modules");
  GIOExtension *extension = g_io_extension_point_get_extension_by_name (ep, "fleur-pair-quick-setting");
  g_assert_nonnull (extension);
  GType type = g_io_extension_get_type (extension);
  GtkWidget *bg = g_object_new (phosh_top_panel_bg_get_type (), NULL);
  gtk_widget_set_size_request (bg, 540, 1200);
  gtk_widget_show (bg);
  GtkWidget *window = gtk_offscreen_window_new ();
  GtkWidget *tile = g_object_new (type, "visible", TRUE, NULL);
  phosh_quick_setting_set_can_show_status (PHOSH_QUICK_SETTING (tile), TRUE);
  gtk_container_add (GTK_CONTAINER (window), tile);
  gtk_window_set_default_size (GTK_WINDOW (window), 148, 56);
  gtk_widget_show (window);
  pump ();
  GObject *arrow = gtk_widget_get_template_child (tile, PHOSH_TYPE_QUICK_SETTING, "arrow_btn");
  g_assert_true (GTK_IS_BUTTON (arrow));
  g_assert_true (gtk_widget_get_visible (GTK_WIDGET (arrow)));
  gboolean shown = FALSE;
  g_signal_connect (tile, "show-status", G_CALLBACK (on_show), &shown);
  gtk_button_clicked (GTK_BUTTON (arrow));
  g_assert_true (shown);
  g_assert_cmpint (attempts, ==, 0);
  g_assert_cmpint (gtk_widget_get_allocated_width (tile), ==, 148);
  PhoshStatusPage *page = phosh_quick_setting_get_status_page (PHOSH_QUICK_SETTING (tile));
  g_assert_nonnull (page);
  GtkWidget *list = phosh_status_page_get_content (page);
  g_assert_true (GTK_IS_LIST_BOX (list));
  g_assert_nonnull (gtk_list_box_get_row_at_index (GTK_LIST_BOX (list), 8));
  float first = percent == 300 ? 1.5 : 3;
  toggle (tile, first);
  screenshot (window, first == 3 ? "scale300.png" : "scale150.png");
  toggle (tile, first == 3 ? 1.5 : 3);
  screenshot (window, actual == 3 ? "scale300.png" : "scale150.png");

  /* Поворот не меняет выбор. Стрелка допускает любой поддерживаемый процент. */
  int before = attempts;
  monitor->transform = PHOSH_MONITOR_TRANSFORM_90;
  gtk_widget_set_size_request (bg, 1200, 540);
  g_signal_emit_by_name (monitor, "configured");
  pump ();
  g_assert_cmpint (attempts, ==, before);
  GtkListBoxRow *row = gtk_list_box_get_row_at_index (GTK_LIST_BOX (list), 4);
  g_signal_emit_by_name (list, "row-activated", row);
  g_assert_cmpfloat (pending, ==, 2);
  confirm ();
  check_label (tile, "200%");
  refuse = TRUE;
  toggle (tile, 3);
  check_label (tile, "200%");
  refuse = FALSE;
  toggle (tile, 3);
  toggle (tile, 1.5);
  refuse = TRUE;
  before = attempts;
  g_signal_emit_by_name (tile, "clicked");
  g_assert_cmpfloat (pending, ==, 2);
  confirm ();
  g_assert_cmpint (attempts, ==, before + 1);
  check_label (tile, "150%");
  refuse = FALSE;
  monitors = 2;
  g_object_notify (shell, "n-monitors");
  g_assert_false (gtk_widget_get_sensitive (tile));
  monitors = 1;
  g_object_notify (shell, "n-monitors");
  gtk_widget_set_size_request (window, 330, 56);
  pump ();
  g_assert_cmpint (gtk_widget_get_allocated_width (tile), ==, 330);
  screenshot (window, "wide.png");
  /* Старый кадр не годится для 300%. Тайм-аут сбрасывает ожидание. */
  gtk_widget_set_size_request (bg, 720, 1600);
  pump ();
  before = attempts;
  g_signal_emit_by_name (tile, "clicked");
  confirm ();
  check_label (tile, "200%");
  for (int i = 0; i < 29; i++)
    pump ();
  g_assert_cmpint (attempts, ==, before + 1);
  gtk_widget_set_size_request (bg, 540, 1200);
  pump ();
  toggle (tile, 3);
  toggle (tile, 1.5);
  g_signal_emit_by_name (tile, "clicked");
  /* Монитор может исчезнуть до dispose, пока ещё идёт переход. */
  g_clear_object (&monitor);
  gtk_widget_destroy (window);
  gtk_widget_destroy (bg);
  g_clear_object (&shell);
  pump ();
  g_print ("OK %d%% -> %.0f%%, menu, rotation, refusal, multi-output, dispose\n", percent, first * 100);
  return 0;
}

#ifndef TEST_SHARED
int main (int argc, char **argv)
{
  g_assert_cmpint (argc, ==, 2);
  return run_test (atoi (argv[1]));
}
#endif
