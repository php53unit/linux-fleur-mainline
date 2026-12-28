// SPDX-License-Identifier: GPL-3.0-or-later
#include "quick-setting.h"
#include <gio/gio.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#ifndef GPS_SOCKET
#ifdef FLEUR_LOG
#define GPS_SOCKET "/run/fleur-gps-log.sock"
#else
#define GPS_SOCKET "/run/fleur-gps.sock"
#endif
#endif

typedef struct {
  PhoshQuickSetting parent;
  PhoshStatusIcon *icon;
  gboolean busy;
  gboolean known;
  guint timer;
} FleurGps;

typedef struct { PhoshQuickSettingClass parent; } FleurGpsClass;
#ifdef FLEUR_LOG
/* Оба модуля загружаются одним процессом, типы GObject должны отличаться. */
typedef FleurGps FleurGpsLog;
typedef FleurGpsClass FleurGpsLogClass;
G_DEFINE_TYPE (FleurGpsLog, fleur_gps_log, PHOSH_TYPE_QUICK_SETTING)
#define fleur_gps_init fleur_gps_log_init
#define fleur_gps_class_init fleur_gps_log_class_init
#define fleur_gps_parent_class fleur_gps_log_parent_class
#define fleur_gps_get_type fleur_gps_log_get_type
#define TILE_NAME "fleur-gps-log"
#define g_io_phosh_plugin_fleur_gps_quick_setting_query g_io_phosh_plugin_fleur_gps_log_quick_setting_query
#else
G_DEFINE_TYPE (FleurGps, fleur_gps, PHOSH_TYPE_QUICK_SETTING)
#define TILE_NAME "fleur-gps"
#endif

static void
request (GTask *task, gpointer source, gpointer data, GCancellable *cancel)
{
  struct sockaddr_un addr = { .sun_family = AF_UNIX, .sun_path = GPS_SOCKET };
  struct timeval limit = { .tv_sec = 6 };
  const char *cmd = data;
  char reply[24] = {0};
  int fd = socket (AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0);
  if (fd >= 0) {
    if (!setsockopt (fd, SOL_SOCKET, SO_RCVTIMEO, &limit, sizeof limit) &&
        !setsockopt (fd, SOL_SOCKET, SO_SNDTIMEO, &limit, sizeof limit) &&
        !connect (fd, (struct sockaddr *)&addr, sizeof addr) &&
        send (fd, cmd, strlen (cmd), MSG_NOSIGNAL) == (ssize_t)strlen (cmd))
      (void) recv (fd, reply, sizeof reply - 1, 0);
    close (fd);
  }
  g_task_return_pointer (task, g_strdup (reply), g_free);
}

static void
render (FleurGps *self, const char *status)
{
  gboolean on = g_str_equal (status, "on");
#ifdef FLEUR_LOG
  const char *text = on ? "Log GPS вкл" :
    g_str_equal (status, "wait") ? "Log GPS…" :
    g_str_equal (status, "imu") ? "Log без IMU" :
    g_str_equal (status, "off") ? "Log GPS выкл" :
    g_str_equal (status, "full") ? "Нет места" :
    g_str_equal (status, "pending") ? "Log GPS…" : "Сбой записи";
  on |= g_str_equal (status, "wait") || g_str_equal (status, "imu");
  const char *icon = on ? "media-record-symbolic" : "media-playback-stop-symbolic";
#else
  const char *icon = on ? "location-services-active-symbolic" : "location-services-disabled-symbolic";
  const char *text = on ? "GPS вкл" : g_str_equal (status, "off") ? "GPS выкл" :
    g_str_equal (status, "busy") ? "GPS занят" : g_str_equal (status, "missing") ? "Нет GPS" :
    g_str_equal (status, "pending") ? "GPS…" : "Сбой GPS";
#endif
  self->known = *status != '\0';
  phosh_status_icon_set_info (self->icon, text);
  g_object_set (self->icon, "icon-name", icon, NULL);
  phosh_quick_setting_set_active (PHOSH_QUICK_SETTING (self), on);
}

static void
finished (GObject *source, GAsyncResult *result, gpointer user)
{
  FleurGps *self = (FleurGps *)source;
  g_autofree char *status = g_task_propagate_pointer (G_TASK (result), NULL);
  self->busy = FALSE;
  if (self->icon)
    render (self, status);
}

static void
submit (FleurGps *self, const char *op)
{
  if (self->busy || !self->icon)
    return;
  self->busy = TRUE;
  if (!g_str_equal (op, "status"))
    render (self, "pending");
  g_autoptr (GTask) task = g_task_new (self, NULL, finished, NULL);
  g_task_set_task_data (task, (gpointer)op, NULL);
  g_task_run_in_thread (task, request);
}

static gboolean
refresh (gpointer data)
{
  submit (data, "status");
  return G_SOURCE_CONTINUE;
}

static void
clicked (FleurGps *self)
{
  gboolean active = phosh_quick_setting_get_active (PHOSH_QUICK_SETTING (self));
  submit (self, !self->known ? "status" : active ? "off" : "on");
}

static void
dispose (GObject *object)
{
  FleurGps *self = (FleurGps *)object;
  g_clear_handle_id (&self->timer, g_source_remove);
  self->icon = NULL;
  G_OBJECT_CLASS (fleur_gps_parent_class)->dispose (object);
}

static void fleur_gps_class_init (FleurGpsClass *klass)
{
  G_OBJECT_CLASS (klass)->dispose = dispose;
}

static void fleur_gps_init (FleurGps *self)
{
  self->icon = g_object_new (PHOSH_TYPE_STATUS_ICON, "visible", TRUE,
                             "icon-size", GTK_ICON_SIZE_MENU, NULL);
  g_object_set (self, "status-icon", self->icon, NULL);
  g_signal_connect (self, "clicked", G_CALLBACK (clicked), NULL);
  render (self, "pending");
  self->timer = g_timeout_add_seconds (3, refresh, self);
  refresh (self);
}

void g_io_module_load (GIOModule *module)
{
  g_type_module_use (G_TYPE_MODULE (module));
  g_io_extension_point_implement ("phosh-quick-setting-widget", fleur_gps_get_type (), TILE_NAME, 10);
}
void g_io_module_unload (GIOModule *module) { }
char **g_io_phosh_plugin_fleur_gps_quick_setting_query (void)
{
  char *points[] = { "phosh-quick-setting-widget", NULL };
  return g_strdupv (points);
}
