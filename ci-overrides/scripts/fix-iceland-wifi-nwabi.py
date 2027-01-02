#!/usr/bin/env python3
"""Run inside the UniXNU-iceland checkout before package/wifi is compiled.

UniXNU-sheng main (d08f67e, 2026-12-30) bumped the Ath12kWifi ABI that
UniXNU-iceland's package/wifi compiles against (Run 30, archive-11
build_wifi.py):

  1. nw_wifi_events.scan_done changed from void (*)(void) to
     void (*)(int success)  -- drivers now call scan_done(0/1).

The original script also handled two more faces of the same drift:
nw_wifi_events grew rx_packet_ex/scan_cache_updated (7 -> 9 fields) and
the WifiScan.h channel carve-out outgrew its 0x600 anchor. Run 74
showed both are now moot: UniXNU-iceland main (c51e631, 2027-01-02)
itself adopted sheng's own shape -- designated initializers for `ev`
and gEvents (unlisted fields zero-init, so -Wmissing-field-initializers
is moot) and a self-sizing MultipleScan/Out workspace that made the
0x600 carve-out obsolete. The only remaining hard errors are the
scan_done signatures, exactly as the ABI header demands:

  IcelandWifiRuntime.cpp:427: error: cannot initialize a member
  subobject of type 'void (*)(int)' with an lvalue of type 'void ()'

This revision fixes exactly those, nothing else:
  - IcelandWifiRuntime.cpp: void onScanDone() -> void onScanDone(int)
  - IcelandWifiNet.cpp:    void on_scan_done() -> void on_scan_done(int)
  - IcelandWifiNet.cpp:    cached_scan_done's bare on_scan_done() call
    -> on_scan_done(1) (a thread_call fired for a finished scan; the
    handler derives completion from driver state, never reads the
    flag -- Runtime.cpp likewise ignores it).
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
runtime.write_text(s)

net = pkg / "IcelandWifiNet.cpp"
s = net.read_text()

old_cb = ("void on_scan_done() { __atomic_store_n(&gScanning, 0u, "
          "__ATOMIC_RELEASE); gScanCursor = 0; post_event(kEvScanDone, nullptr, 0); }")
new_cb = ("void on_scan_done(int /* success */) { __atomic_store_n(&gScanning, 0u, "
          "__ATOMIC_RELEASE); gScanCursor = 0; post_event(kEvScanDone, nullptr, 0); }")
assert old_cb in s, "Net.cpp: on_scan_done body not found; layout changed?"
s = s.replace(old_cb, new_cb, 1)

old_cached = ("void cached_scan_done(thread_call_param_t, thread_call_param_t) "
              "{ on_scan_done(); }")
new_cached = ("void cached_scan_done(thread_call_param_t, thread_call_param_t) "
              "{ on_scan_done(1); }")
assert old_cached in s, "Net.cpp: cached_scan_done body not found; layout changed?"
s = s.replace(old_cached, new_cached, 1)

net.write_text(s)

print("package/wifi: scan_done(int) signatures adapted (sheng d08f67e ABI)")
