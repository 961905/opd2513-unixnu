#!/usr/bin/env python3
"""Run inside the UniXNU-iceland checkout before package/wifi is compiled.

UniXNU-sheng main (d08f67e, 2026-12-30) bumped the Ath12kWifi ABI that
UniXNU-iceland's package/wifi compiles against (Run 30, archive-11
build-iceland-legacy-display -> build_wifi.py):

  1. nw_wifi_events.scan_done changed from void (*)(void) to
     void (*)(int success)  -- drivers now call scan_done(0/1).
  2. Two trailing members were appended to nw_wifi_events:
     rx_packet_ex(void*, size_t, nw_packet_reader, uint32_t csum_flags)
     and scan_cache_updated(void). Designated-free positional
     initializers must now list 9 fields (-Wmissing-field-initializers
     is fatal under -Werror in this build).

UniXNU-iceland's package/wifi (d0016a4, 2026-12-28) predates both:
IcelandWifiRuntime.cpp defines `void onScanDone()` and initializes
`ev` with 7 positional elements; IcelandWifiNet.cpp defines
`on_scan_done()` (no parameter) and its gEvents initializer likewise
carries 7. Both fail against the new header exactly as observed:

  IcelandWifiRuntime.cpp:426:9: error: cannot initialize a member
  subobject of type 'void (*)(int)' with an lvalue of type 'void ()'
  IcelandWifiRuntime.cpp:427:5: error: missing field 'rx_packet_ex'
  initializer [-Werror,-Wmissing-field-initializers]

This script applies the same shape sheng's own package/WifiNet.cpp
adopted for the new ABI: the scan callback accepts the success flag
(ignored by the iceland handlers, which derive completion from driver
state), and the event initializers pass nullptr for the two optional
tail fields. Every other symbol the two translation units use was
verified present and unchanged in the new nw_abi.h / nw_control.h
(nw_wifi_status fields, nw_bss_info, NW_STA_*, NW_RES_*,
NW_CONTROL_*, scan/bss/connect/power/m3 functions), so the patch is
deliberately minimal.
"""
import sys
from pathlib import Path

pkg = Path(sys.argv[1]) / "package" / "wifi"

runtime = pkg / "IcelandWifiRuntime.cpp"
s = runtime.read_text()

old_cb = "void onScanDone() {"
new_cb = "void onScanDone(int /* success */) {"
assert old_cb in s, f"Runtime.cpp: '{old_cb}' not found; layout changed?"
s = s.replace(old_cb, new_cb, 1)

old_ev = ("static const struct nw_wifi_events ev = {\n"
          "        onScanDone, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr\n"
          "    };")
new_ev = ("static const struct nw_wifi_events ev = {\n"
          "        onScanDone, nullptr, nullptr, nullptr, nullptr, nullptr, nullptr,\n"
          "        nullptr, nullptr  /* rx_packet_ex, scan_cache_updated (ABI d08f67e) */\n"
          "    };")
assert old_ev in s, "Runtime.cpp: ev initializer not found; layout changed?"
s = s.replace(old_ev, new_ev, 1)
runtime.write_text(s)

net = pkg / "IcelandWifiNet.cpp"
s = net.read_text()

old_cb = ("void on_scan_done() { __atomic_store_n(&gScanning, 0u, "
          "__ATOMIC_RELEASE); gScanCursor = 0; post_event(kEvScanDone, nullptr, 0); }")
new_cb = ("void on_scan_done(int /* success */) { __atomic_store_n(&gScanning, 0u, "
          "__ATOMIC_RELEASE); gScanCursor = 0; post_event(kEvScanDone, nullptr, 0); }")
assert old_cb in s, f"Net.cpp: on_scan_done body not found; layout changed?"
s = s.replace(old_cb, new_cb, 1)

old_ge = ("const struct nw_wifi_events gEvents = { on_scan_done, on_connect_done, "
          "on_link_lost, on_rx, flush_rx, on_rx_packet, on_link_update };")
new_ge = ("const struct nw_wifi_events gEvents = { on_scan_done, on_connect_done, "
          "on_link_lost, on_rx, flush_rx, on_rx_packet, on_link_update,\n"
          "                                        nullptr, nullptr  /* rx_packet_ex, "
          "scan_cache_updated (ABI d08f67e) */ };")
assert old_ge in s, "Net.cpp: gEvents initializer not found; layout changed?"
s = s.replace(old_ge, new_ge, 1)
net.write_text(s)

print("package/wifi: nw_wifi_events ABI (sheng d08f67e) adapted: "
      "scan_done(int), 9-field event initializers")
