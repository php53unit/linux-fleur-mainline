/* SPDX-License-Identifier: GPL-3.0-or-later */
#include <assert.h>
#include "fleur-sim-policy.h"

int main (void)
{
  assert (fleur_sim_can_select (1, 8, 2, 0, 0));
  assert (fleur_sim_can_select (2, 6, 2, 0, 0));
  assert (!fleur_sim_can_select (0, 8, 2, 0, 0));
  assert (!fleur_sim_can_select (2, 3, 2, 0, 0));
  assert (!fleur_sim_can_select (2, 8, 2, 1, 0));
  assert (!fleur_sim_can_select (2, 9, 2, 0, 0));
  assert (!fleur_sim_can_select (2, 8, 1, 0, 0));
  assert (!fleur_sim_can_select (2, 8, 2, 0, 1));
  return 0;
}
