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
state), the event initializers pass nullptr for the two optional tail
fields, and — Run 31 follow-ups, same drift two call sites deeper:

  3. cached_scan_done() called on_scan_done() bare; sheng's WifiNet
     posts the scan-done event inline instead (the cache-answer path
     never consumed the success flag).
  4. The names-behind-request carve-out anchored at 0x600, which the
     new WifiScan.h channel constants (0x214 + 128*12 = 2068) now
     exceed, hard-failing that static_assert; sheng anchors at 0x900
     and iceland's Out union (10240 B) holds 0x900 + 408 with room.

Compile-time dependencies of both translation units were swept against
the new headers after each round: every SHENG_WIFI_* constant, every
sheng_wifi_*/nw_* function and every nw_wifi_events/nw_bss_info/
nw_wifi_status member resolves, so the patch stays minimal.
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

# Run 31 follow-ups (the same ABI/header drift, two more call sites):
#
# 1. Net.cpp:276 — cached_scan_done is a thread_call handler that invoked
#    on_scan_done() with no argument. sheng's own WifiNet.cpp dropped the
#    call and posts the scan-done event inline (the handler fires when a
#    cache-answered scan completes: nothing consumed the success flag).
old_cached = ("void cached_scan_done(thread_call_param_t, thread_call_param_t) "
              "{ on_scan_done(); }")
new_cached = ("void cached_scan_done(thread_call_param_t, thread_call_param_t) "
              "{ __atomic_store_n(&gScanning, 0u, __ATOMIC_RELEASE); gScanCursor = 0; "
              "post_event(kEvScanDone, nullptr, 0); }")
assert old_cached in s, "Net.cpp: cached_scan_done body not found; layout changed?"
s = s.replace(old_cached, new_cached, 1)

# 2. Net.cpp:753/755 — the names-behind-request carve-out moved when sheng's
#    WifiScan.h grew its channel list (SHENG_WIFI_SCAN_MULTIPLE_CHANNELS is
#    now 0x214, so channels+read entries = 2068 > the old 0x600 anchor, and
#    the static_assert went from trivially true to hard-false). sheng's
#    WifiNet.cpp anchors at 0x900; iceland's Out union is 10240 bytes, so the
#    sheng values fit with room to spare (0x900 + 408 <= 10240).
s = s.replace("static_assert(0x600 >= SHENG_WIFI_SCAN_MULTIPLE_CHANNELS",
              "static_assert(0x900 >= SHENG_WIFI_SCAN_MULTIPLE_CHANNELS", 1)
s = s.replace("0x600 + sizeof(sheng_wifi_scan_multiple) <= sizeof(Out)",
              "0x900 + sizeof(sheng_wifi_scan_multiple) <= sizeof(Out)", 1)
s = s.replace("reinterpret_cast<sheng_wifi_scan_multiple *>(out.raw + 0x600)",
              "reinterpret_cast<sheng_wifi_scan_multiple *>(out.raw + 0x900)", 1)
assert "0x600" not in s, "Net.cpp: a 0x600 anchor survived the ABI fix"
net.write_text(s)

print("package/wifi: nw_wifi_events ABI (sheng d08f67e) adapted: "
      "scan_done(int), 9-field event initializers")
