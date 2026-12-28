// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "monitor.h"

/* Экспортируемая часть plugin-shell.h и monitor-manager.h из Phosh 0.46.
 * Остальные зависимости оболочки не нужны отдельному модулю. */
typedef struct _PhoshShell PhoshShell;
typedef struct _PhoshMonitorManager PhoshMonitorManager;

PhoshShell *phosh_shell_get_default (void);
PhoshMonitor *phosh_shell_get_primary_monitor (PhoshShell *shell);
PhoshMonitorManager *phosh_shell_get_monitor_manager (PhoshShell *shell);
GType phosh_monitor_manager_get_type (void);
#define PHOSH_IS_MONITOR_MANAGER(m) G_TYPE_CHECK_INSTANCE_TYPE ((m), phosh_monitor_manager_get_type ())
void phosh_monitor_manager_set_monitor_scale (PhoshMonitorManager *self, PhoshMonitor *monitor, double scale);
void phosh_monitor_manager_apply_monitor_config (PhoshMonitorManager *self);
