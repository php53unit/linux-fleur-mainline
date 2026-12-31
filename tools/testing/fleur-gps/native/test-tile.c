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
  gtk_widget_show (GTK_WIDGET (gps));
  gtk_widget_show (win);
  pump ();
  assert (!gps->busy);
#ifdef FLEUR_LOG
  const char *states[] = {"on", "wait", "imu", "full", "error", "off"};
  int active_count = 3;
#else
  const char *states[] = {"on", "busy", "missing", "error", "off"};
  int active_count = 1;
#endif
  for (int i = 0; i < G_N_ELEMENTS (states); i++) {
    render (gps, states[i]);
    pump ();
    assert (phosh_quick_setting_get_active (PHOSH_QUICK_SETTING (gps)) == (i < active_count));
#ifdef FLEUR_LOG
    g_autoptr (GdkPixbuf) pic = gtk_offscreen_window_get_pixbuf (GTK_OFFSCREEN_WINDOW (win));
    g_autofree char *filename = g_strdup_printf ("log-%s.png", states[i]);
    assert (gdk_pixbuf_save (pic, filename, "png", NULL, NULL));
#endif
    assert (gtk_widget_get_allocated_width (GTK_WIDGET (gps)) == 148);
  }
  g_signal_emit_by_name (gps, "clicked");
  assert (gps->busy);
  pump ();
  assert (!gps->busy && !gps->known);
  gtk_widget_destroy (win);
  return 0;
}
