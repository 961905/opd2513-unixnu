#!/usr/bin/env python3
"""Run inside the UniXNU-iceland checkout before archive-10
(build-iceland-source-storage.py) compiles package/IcelandSourceStorage.cpp.

Run 77 exposed the fourth face of the c51e631 merge debt (after the
scan_done(int) signatures, the phantom nw_wifi_trigger_recovery and the
stale IcelandWifiProbe.o move entry, all fixed in fix-iceland-wifi-nwabi.py
and fix-iceland-legacydisplay-wifiobjs.py):

Upstream 97758fa ("iceland: sync UFS3 ...", 2026-12-30) added a 16-slot
UFS Multi-Queue layer to package/: IcelandUfsApi.h gained ten new
primitive declarations and IcelandSourceStorage.cpp grew 19 call sites
(NativeUfs::start's mq_configure + 16-slot self-test, the SPI 0x109 IRQ
handler, the heartbeat retry, and the iceland_ufs_mq_read/write_unixnu
wrappers). No published branch defines any of them -- the pexpert patch
(iceland-board-ufs-pac.patch, series[0]) provides only the
single-channel SCSI unixnu_* set, and the soc/arch/os series define
nothing either. Upstream main therefore does not link against the tree
it pins. The second kernel link of Run 77 (the first, bootstrap pass
still shows the same design-internal 15 symbols as Run 73):

  Undefined symbols for architecture arm64e:
    "_opd_ufs_irq_handle", ... in libShengUfs.a(IcelandSourceStorage.o)
    ... 10 MQ/IRQ symbols total

(The original 15 bootstrap symbols WERE all satisfied by the archive
force_loads; the 64 "incompatible arm64e ABI" warnings are cosmetic,
not the failure.)

Upstream's own runtime design keeps every caller safe when the MQ layer
never activates: iceland_ufs_mq_read/write_unixnu fall back to the
pexpert opd_ufs_unixnu_read/write whenever g_mq_active is false, and
g_mq_active only becomes true if opd_ufs_mq_configure returns 0 AND the
strict 16-slot read-only self-test passes. tryAttachUfsIrq only runs
behind cfgRc == 0, so with a failing configure the IRQ handler is never
registered either. Exact-behaviour stubs are therefore sufficient --
and safer than wiring a half-understood DMA engine on hardware that
has never exercised it:

  mq_configure  -> -1   start() logs "fallback-mq-cfg rc=-1" and keeps
                         the verified single-channel unixnu path
  mq_read/write -> -1   unreachable while configure fails; present for
                         link completeness of the wrappers
  recover       -> -1   only called after a failed MQ op
  probe_coherent -> 0   mq_set_coherent -> no-op
  irq_set_enabled -> nop, irq_handle -> 0, slot_busy -> 0
                         (IRQ never attaches behind cfgRc != 0)
  probe_gear    -> -1   writes an explanatory string; start() ignores
                         the rc and only logs it

The unixnu_* single-channel SCSI path this falls back to is exactly
what the Run 69-73 kernels shipped and what this device has booted.
"""
import sys
from pathlib import Path

src = Path(sys.argv[1]) / "package" / "IcelandSourceStorage.cpp"
s = src.read_text()

if "opd_ufs_mq_configure(void *" in s:
    print("source-storage: MQ/IRQ stubs already present; nothing to do")
    sys.exit(0)

old = '#include "IcelandUfsApi.h"\n'
assert s.count(old) == 1, \
    "source-storage: IcelandUfsApi.h include not found exactly once; layout changed?"

stubs = '''
/* CI (fix-iceland-sourcestorage-mqstubs.py): upstream 97758fa declares a
 * 16-slot UFS Multi-Queue layer in IcelandUfsApi.h and calls it from this
 * file, but no published branch defines the primitives -- the pexpert
 * patch only provides the single-channel SCSI unixnu_* set. Exact stubs
 * keep the MQ layer permanently inactive: opd_ufs_mq_configure returns
 * -1, so NativeUfs::start logs "fallback-mq-cfg" and every IO takes the
 * g_mq_active == false branch, i.e. the Run 69-73-verified unixnu path.
 * Defined here (the only TU referencing them) to avoid duplicate symbols.
 */
extern "C" {
int  opd_ufs_mq_configure(void *, uint64_t, void * const *, const uint64_t *,
                          uint32_t, uint32_t, void (*)(uint32_t, uint32_t))
{ return -1; }
int  opd_ufs_mq_read(uint32_t, uint64_t, uint32_t, void *) { return -1; }
int  opd_ufs_mq_write(uint32_t, uint64_t, uint32_t, const void *, int) { return -1; }
int  opd_ufs_mq_probe_coherent(const void *) { return 0; }
void opd_ufs_mq_set_coherent(int) {}
int  opd_ufs_recover(void) { return -1; }
void opd_ufs_irq_set_enabled(int) {}
uint32_t opd_ufs_irq_handle(void) { return 0u; }
int  opd_ufs_slot_busy(uint32_t) { return 0; }
int  opd_ufs_probe_gear(char *out, size_t out_sz)
{
    if (out && out_sz) {
        const char *msg = "stub: MQ primitives undefined upstream (97758fa)";
        size_t i = 0;
        for (; msg[i] && i + 1 < out_sz; ++i) out[i] = msg[i];
        out[i] = '\\0';
    }
    return -1;
}
}
'''

s = s.replace(old, old + stubs, 1)

for sym in ("opd_ufs_mq_configure", "opd_ufs_mq_read", "opd_ufs_mq_write",
            "opd_ufs_mq_probe_coherent", "opd_ufs_mq_set_coherent",
            "opd_ufs_recover", "opd_ufs_irq_set_enabled", "opd_ufs_irq_handle",
            "opd_ufs_slot_busy", "opd_ufs_probe_gear"):
    assert f"{sym}(void" in s or f"{sym}(" in s, f"{sym} stub missing"

src.write_text(s)

print("source-storage: 10 MQ/IRQ primitive stubs injected "
      "(upstream 97758fa declarations without definitions; "
      "MQ stays inactive, IO keeps the verified unixnu path)")
