#!/bin/bash
# Используем замену ресурса только для проверенной сборки Phosh.
set -eu
resource=/mobi/phosh/ui/quick-settings.ui
overlay=/usr/local/share/fleur-phosh/quick-settings.ui
plugin=/usr/lib/aarch64-linux-gnu/phosh/plugins/libphosh-plugin-fleur-cellular-quick-setting.so
expected=eb10d6583cc7dd190836eff822e199c8f85f5be4ded385c9769f573a3616ef52
unset G_RESOURCE_OVERLAYS
if [[ -r "$overlay" && -r "$plugin" ]] &&
   gsettings get sm.puri.phosh.plugins quick-settings 2>/dev/null | grep -Fq "'fleur-cellular'"; then
  enabled=yes
else
  enabled=no
fi
if [[ $enabled == yes ]] &&
   [[ $(gresource extract /usr/libexec/phosh "$resource" | sha256sum | cut -d' ' -f1) == "$expected" ]]; then
  export G_RESOURCE_OVERLAYS="$resource=$overlay"
fi
clock=/usr/local/lib/fleur-lte/libfleur-clock.so
panel=/mobi/phosh/ui/top-panel.ui
if [[ -r "$clock" ]] &&
   [[ $(gresource extract /usr/libexec/phosh "$panel" | sha256sum | cut -d' ' -f1) == f73a7673184c4ce153d84a890332ad12c9eef13301b658ea1eb0d9b88e02eb1e ]]; then
  export FLEUR_PREVIOUS_GTK_MODULES="${GTK_MODULES:-}"
  export GTK_MODULES="${GTK_MODULES:+$GTK_MODULES:}$clock"
fi
exec /usr/libexec/phosh "$@"
