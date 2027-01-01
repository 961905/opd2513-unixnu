#!/usr/bin/env python3
"""Port NativeAdrenoRing::restorePreemptState into the vendored A8XX ring (Run 35 follow-up).

Run 35's final link died on, among 21 symbols:

  ___ZN16NativeAdrenoRing19restorePreemptStateEPFyPvES0_j, referenced from
  NativeAdrenoSubmit::driveSwitch in libAdreno740.a(NativeAdrenoSubmit.o)

The CI compiles the FRAMEWORK Adreno740 kit at main HEAD: UniXNU main bumped
Adreno740 to 9bf91609 on 2026-12-27 (afbbc2c0b7), whose Submit.cpp:716 calls
ring(0)->restorePreemptState(now_fn, now_cookie, PreemptSeedTimeoutUs) after a
preemption switch. The device repo vendors its own NativeAdrenoRing.cpp
(package/adreno840/, ported from an older Adreno740 at fabdf173-era, the rev
the sibling bring-up linked green on 12-28) which predates the method — hence
the undefined symbol.

Swapping the vendored Ring.cpp for the framework's is NOT an option, checked
and rejected: the vendored file is a real A8XX register port (CP_APERTURE_CNTL_
HOST 0x081c host/BV aperture banking, CP_SCRATCH_GLOBAL(2) 0x082c,
RBBM_PERFCTR_SRAM_INIT 0x0449 / STATUS 0x019f, 9-word prologue, 28-word reset
sequence), while the framework Ring.cpp is written for A740-class hardware
(scratch 0x0885, perfctr 0x050e/0x050f, 13-word prologue, 26-word reset).
It would compile against the shared NativeAdrenoRing.h (framework
9bf91609 — every member restorePreemptState touches exists in the vendored
object too) but would program A7XX register/sequence values into an A8XX CP.

This script instead appends the missing method — verbatim from the framework
9bf91609 Ring.cpp:457-501 — to the vendored Ring.cpp, directly before
NativeAdrenoRing::program(). The packet stream it emits uses only opcode
values shared by both hardware generations (CP_THREAD_CONTROL 0x17,
CP_SET_MARKER 0x65, CP_SET_PSEUDO_REG 0x56, CP_SET_AMBLE 0x55,
CP_CONTEXT_SWITCH_YIELD 0x6b) and the A8XX-programmed preemption record the
vendored code already maintains (record_iova_, set by setPreemptRecords /
initPreemptPage; the amble lives at fence_iova_ + RingPostambleOffset exactly
as in the vendored emitPrologue). The IFPC markers 0x101/0x100 match the
vendored prologue's own marker use (NativeAdrenoRing.cpp:184,259).

Assert-guarded on both ends: the exact call-site anchor and a marker that the
method was already ported fail loudly; the inserted block is keyed by a
unique header comment so re-runs are idempotent.
"""
import sys
from pathlib import Path

ring = Path(sys.argv[1]) / "package" / "adreno840" / "NativeAdrenoRing.cpp"
s = ring.read_text()

assert "restorePreemptState" not in s, "vendored Ring already defines restorePreemptState; drift re-checked?"

# The framework's restorePreemptState sits right before program(); the vendored
# file has the same layout, so anchor there.
anchor = "IOReturn NativeAdrenoRing::program()"
assert anchor in s, "program() not found; vendored Ring layout changed?"

PORT = '''/* Preemption switch recovery (ported from framework Adreno740 9bf91609
 * NativeAdrenoRing.cpp:457; its Submit.cpp:716 driveSwitch calls this after the
 * CP lands on this ring). The packet stream uses only opcode values shared by
 * A7XX and A8XX (THREAD_CONTROL/SET_MARKER/SET_PSEUDO_REG/SET_AMBLE/
 * CONTEXT_SWITCH_YIELD) and this ring's own A8XX preemption record. */
IOReturn NativeAdrenoRing::restorePreemptState(uint64_t (*now_us)(void *),void *clock_cookie,uint32_t timeout_us)
{
    if(!attached_ || poisoned_ || !preempt_ || !current_)return kIOReturnNotReady;
    const uint32_t size_words=(uint32_t)(ring_bytes_/4),mask=size_words-1;
    uint32_t rptr=0;IOReturn status=readRptr(&rptr);
    if(status)return status;
    const uint32_t used=(next_-rptr)&mask;
    /* 32 dwords (128 bytes = 4 * RingBlockBytes so the CP RPTR shadow advances cleanly to end):
     * THREAD_CONTROL(BOTH) + SET_MARKER(0x101) + THREAD_CONTROL(SYNC|BR) + SET_PSEUDO_REG + SET_AMBLE +
     * THREAD_CONTROL(BOTH) + SET_MARKER(0x100) + CP_CONTEXT_SWITCH_YIELD (upstream Linux a6xx_gpu.c order). */
    constexpr uint32_t RingRestorePreemptWords=2u+2u+2u+13u+4u+2u+2u+5u;
    if(RingRestorePreemptWords+8>size_words-used)return kIOReturnNoResources;
    uint32_t words[RingRestorePreemptWords]={0};
    const uint32_t br=RingSyncThreads|RingThreadBr,both=RingThreadBoth,mStart=0x101,mEnd=0x100;
    const uint32_t pseudo[12]={RingPseudoSmmuInfo,0,0,RingPseudoNonSecureSave,(uint32_t)record_iova_,(uint32_t)(record_iova_>>32),
        RingPseudoNonPrivSave,0,0,RingPseudoCounter,0,0};
    const uint64_t ambleAddr=fence_iova_+RingPostambleOffset;
    const uint32_t amble[3]={(uint32_t)ambleAddr,(uint32_t)(ambleAddr>>32),RingPostambleWords|(3u<<20)};
    const uint32_t floor[4]={0,0,1,0};
    size_t n=packet(words,0,RingThreadControl,&both,1);
    if(n)n=packet(words,n,RingSetMarker,&mStart,1);
    if(n)n=packet(words,n,RingThreadControl,&br,1);
    if(n)n=packet(words,n,RingSetPseudoReg,pseudo,12);
    if(n)n=packet(words,n,RingSetAmble,amble,3);
    if(n)n=packet(words,n,RingThreadControl,&both,1);
    if(n)n=packet(words,n,RingSetMarker,&mEnd,1);
    if(n)n=packet(words,n,RingContextSwitchYield,floor,4);
    if(n!=RingRestorePreemptWords)return poison();
    for(uint32_t i=0;i<RingRestorePreemptWords;++i)ring_[(next_+i)&mask]=words[i];
    const uint32_t end=(next_+RingRestorePreemptWords)&mask;
    if(cache_.publish(cache_.cookie,ring_,ring_bytes_) || io_.barrier(io_.cookie))return poison();
    if(writeWptr(end))return kIOReturnIOError;
    next_=end;
    restore_wptr_=false;
    const uint64_t start=now_us?now_us(clock_cookie):0;
    for(uint32_t polls=0;;++polls) {
        status=readRptr(&rptr);
        if(status)return status;
        if(rptr==end)return kIOReturnSuccess;
        if(!secondary_ && io_.read32) {
            uint32_t hw_rptr=0;
            if(io_.read32(io_.cookie,RingRptr,&hw_rptr))return poison();
            if(hw_rptr==end) {rptr_shadow_=end;return kIOReturnSuccess;}
        }
        if((now_us && now_us(clock_cookie)-start>=timeout_us) || polls>=timeout_us)return kIOReturnTimeout;
        IODelay(1);
    }
}
'''
assert "restorePreemptState into the vendored A8XX ring" not in s, "port already applied"
s = s.replace(anchor, PORT + anchor, 1)
assert "NativeAdrenoRing::restorePreemptState" in s, "port did not land"
ring.write_text(s)
print("package/adreno840/NativeAdrenoRing.cpp: ported restorePreemptState "
      "(framework 9bf91609) ahead of program(); A8XX register set untouched")
