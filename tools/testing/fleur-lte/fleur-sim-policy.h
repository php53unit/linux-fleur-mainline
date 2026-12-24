/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once

/* Переключение не должно прерывать активный канал передачи данных. */
static inline int
fleur_sim_can_select (int slot, int state, unsigned int slots, unsigned int bearers,
                      int busy)
{
  return (slot == 1 || slot == 2) && slots == 2 && !bearers && !busy &&
         (state == 6 || state == 7 || state == 8);
}
