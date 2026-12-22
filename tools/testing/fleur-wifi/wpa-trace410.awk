# Выводим только фиксированные маркеры. Исходные строки не сохраняются.
function event(token) { print token; fflush() }
/WPA: RX message 1 of 4-Way Handshake/ {event("RX1")}
/WPA: Sending EAPOL-Key 2\/4/ {event("TX2")}
/WPA: RX message 3 of 4-Way Handshake/ {event("RX3")}
/WPA: Sending EAPOL-Key 4\/4/ {event("TX4")}
/WPA: Key negotiation completed/ {event("COMPLETE")}
/WPA: (Invalid|Could not verify) EAPOL-Key MIC/ {event("MIC_REJECT")}
/nl80211: Key management set key failed|WPA: Failed to set (PTK|GTK)/ {event("KEY_INSTALL_FAIL")}
/WRONG_KEY/ {event("WRONG_KEY")}
/AUTH-REJECT/ {event("AUTH_REJECT")}
/ASSOC-REJECT/ {event("ASSOC_REJECT")}
/NETWORK-NOT-FOUND/ {event("NETWORK-NOT-FOUND")}
/SCAN-FAILED/ {event("SCAN-FAILED")}
/Failed to initialize driver interface/ {event("DRIVER-INIT-FAILED")}
/CTRL-EVENT-DISCONNECTED/ {event("CTRL-EVENT-DISCONNECTED")}
