// SPDX-License-Identifier: GPL-3.0-or-later
#include <assert.h>
#include "quick-setting.h"
GType phosh_status_page_placeholder_get_type (void) { return GTK_TYPE_BIN; }
#include "tile.c"

static void pump (void)
{
  for (int i = 0; i < 150; i++) {
    while (g_main_context_iteration (NULL, FALSE)) {}
    g_usleep (1000);
  }
}

int main (int argc, char **argv)
{
  gtk_init (&argc, &argv);
  GtkWidget *win = gtk_offscreen_window_new ();
  gtk_window_set_default_size (GTK_WINDOW (win), 148, 58);
  FleurGps *gps = g_object_new (fleur_gps_get_type (), NULL);
  gtk_container_add (GTK_CONTAINER (win), GTK_WIDGET (gps));
  gtk_widget_show_all (win);
  pump ();
  assert (!gps->busy);
  const char *states[] = {"on", "busy", "missing", "error", "off"};
  for (int i = 0; i < 5; i++) {
    render (gps, states[i]);
    pump ();
    assert (phosh_quick_setting_get_active (PHOSH_QUICK_SETTING (gps)) == (i == 0));
    assert (gtk_widget_get_allocated_width (GTK_WIDGET (gps)) == 148);
  }
  g_signal_emit_by_name (gps, "clicked");
  assert (gps->busy);
  pump ();
  assert (!gps->busy && !gps->known);
  gtk_widget_destroy (win);
  return 0;
}
