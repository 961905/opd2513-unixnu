#!/usr/bin/env python3
"""Inert definitions of the board hooks the iceland kernel links against.

Run 35 (53068297923) was the first build to reach the final kernel link, and it
died there on 21 undefined symbols. The sibling bring-up (liuliujustin8-ly/
UniXNU-iceland, run 52266471555) linked a full kernel.macho on 2026-12-28 with
a completely disjoint undefined set (7 symbols, zero overlap) — the drivers it
used were Adreno740 fabdf173, ArmCpu 7620b651, AppleKeyStoreState 309cf585,
GopFramebuffer 2bb3503f. UniXNU main bumped the same submodules the next
morning (45d3308c93, 2026-12-28 10:59Z: GopFramebuffer -> 9c23b50,
AppleKeyStoreState -> 25b0619f; afbbc2c0b7, 2026-12-27: Adreno740 ->
9bf91609), and the CI clones main HEAD, so every run since then carries the
new weak_import references:

  ArmCpu 3c8744fc (pinned since before the sibling's run) declares
    arm64_platform_idle_enter_hook / resume_hook, native_legacy_panel_off,
    native_external_display_active, sheng_system_sleeping and
    sheng_sched_has_active_gpu_render and reads them in psciIdleEnter()
    (ArmCpu.cpp:1192-1198); m2468 defines the same set in its board hooks.
  The device probes' own weak_imports were never satisfied because zhang never
    got this deep: IcelandBatteryProbe (armcpu_psci_idle_entries[8],
    armcpu_psci_idle_fails[8], armcpu_sleep_psci_entries,
    armcpu_sleep_psci_depth — telemetry only, putU32 of counters nothing
    increments), IcelandDwc3 (armcpu_psci_idle_hold — host-mode holds the
    idle power-down; a no-op keeps the idle path unchanged).
  AppleKeyStoreState 25b0619f (Run 36's checkout; 309cf585 in the sibling's
    green run had none of these) declares native_aks_per_user_not_found /
    soft_screen_lock (mode queries: <0 falls through to the built-in
    XNU_TARGET_OS_OSX default, so 0 keeps the probe inert) and
    native_aks_call_detail (a diagnostics tap; a no-op drops it).
  GopFramebuffer 9c23b50 declares native_legacy_gpu_bind / delivered from
    NativeGOPPresenter (offer/waitSwap call into the legacy display's
    presenter plumbing; the device dp/NativeLegacyDisplay.cpp predates the
    split and defines neither — it only defines native_legacy_gpu_complete).
  Adreno740 9bf91609 NativeAdrenoPublish calls sheng_sched_note_gpu_client_
    thread (the sheng AMP scheduler's GPU-client note; the liuliujustin8-ly
    iceland fork defines it as a no-op with exactly this rationale).
  RamBlock 847e7207 NativeRamBlock calls native_ufs_store_readv (a sheng UFS
    multi-run read fast path; the readv() helper falls back to sequential
    reads when the symbol is absent, so 0 == "not present" would be wrong at
    the ABI level — but the guard is `if (!&native_ufs_store_readv ...)`,
    and a STRONG definition makes the address non-null, so the stub must
    return nonzero-failure-free success: return 0 mirroring the sequential
    path's all-blocks-read contract is unreachable here because readv() only
    calls it when count <= 1 + kDirectMaxExtra; returning 0 means success in
    the readv contract `!= 0` check — see NativeRamBlock.cpp:117-125, the
    call site tests `native_ufs_store_readv(out, count) != 0` for FAILURE,
    so 0 == success).
  OSKext.cpo references ___llvm_profile_get_size_for_buffer_internal /
    ___llvm_profile_write_buffer_internal for PGO-instrumented kexts only
    (libkern/c++/OSKext.cpp OSKextGrabPgoDataLocked); no instrumented kext
    ships in this build, so 0-size/failure stubs are inert. Signatures from
    llvm's InstrProfiling.h (10/8 trailing const-char* boundary pairs; the
    elden and onepluspad-2pro ports stub the same shapes).

arm64_platform_sleep_hook is NOT here: patches/xnu-12377/iceland-platform-
sleep.patch defines it in the kernel itself (L15: `void (*arm64_platform_
sleep_hook)(boolean_t boot_cpu) = NULL;`) — a stub would be a duplicate
symbol (the m2468 sheng_dump_user_backtrace lesson, run 52795062538).

Every definition is strong on purpose. A weak definition bound to a
weak_import reference leaves the kernel with chained-fixup imports (ld64
keeps the bind so a stronger definition could win) and XnuPrelink refuses a
kernel with imports ("Chained fixup imports are not supported", run
52790965819). A definition elsewhere replaces its stub here instead of
overriding it; the duplicate-symbol error of the link names the one to
delete.

Runs from the kernel archive plan with the assembled tree as cwd (the
workflow wires it into the device repo's board.toml archives next to
m2468's "device:scripts/build-board-hooks.py" entry); writes
build/board-hooks/libBoardHooks.a (linked through CONFIG_XNU_EXTRA_LD_
ARCHIVES in the defconfig, consumed by build-xnu-4k-baseline.sh:815) and
build/board-hooks/build-report.json.

The runner has no xcrun: the cross clang and its exact -target/-isysroot are
replayed from the compile record JSON of a file the kernel pass already
built (recipe_path below), the same trick build-iceland-adreno840.py uses.
kernel_target.check_object (scripts/, PYTHONPATH) re-verifies the object is
arm64e at the kernel's deployment target; nm (llvm-nm from the same
toolchain) verifies every hook symbol is really defined before the archive
is declared good.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / 'scripts'))
from kernel_target import TRIPLE, check_object  # noqa: E402

OUT = Path.cwd() / 'build' / 'board-hooks'
OUT.mkdir(parents=True, exist_ok=True)

HOOKS = [
    # ArmCpu psciIdleEnter() readers (m2468 defines the same trio of void* slots
    # so ArmCpu can install its hooks at runtime; NULL keeps the stock paths).
    'arm64_platform_idle_enter_hook',
    'arm64_platform_idle_resume_hook',
    # ArmCpu psciIdleEnter() policy inputs + the battery/Dwc3 telemetry/hold set.
    'native_legacy_panel_off',
    'native_external_display_active',
    'sheng_system_sleeping',
    'sheng_sched_has_active_gpu_render',
    'armcpu_psci_idle_entries',
    'armcpu_psci_idle_fails',
    'armcpu_psci_idle_hold',
    'armcpu_sleep_psci_entries',
    'armcpu_sleep_psci_depth',
    # AppleKeyStoreState 25b0619f mode queries + diagnostics tap.
    'native_aks_per_user_not_found',
    'native_aks_soft_screen_lock',
    'native_aks_call_detail',
    # GopFramebuffer 9c23b50 presenter->legacy-display plumbing.
    'native_legacy_gpu_bind',
    'native_legacy_gpu_delivered',
    # Adreno740 9bf91609 Publish GPU-client note (sheng AMP scheduler hint).
    'sheng_sched_note_gpu_client_thread',
    # RamBlock 847e7207 sheng-UFS multi-run read fast path.
    'native_ufs_store_readv',
    # OSKext.cpo PGO-instrumented-kext runtime (never exercised here).
    # ld's diagnostic prints the Mach-O name (3 underscores = C identifier's
    # own 2 + the Mach-O prefix); the C identifier has TWO leading underscores.
    '__llvm_profile_get_size_for_buffer_internal',
    '__llvm_profile_write_buffer_internal',
]

#_nm verification compares plain C identifiers (the Mach-O leading underscore
#_is stripped exactly once in the nm scan below).
NM_HOOKS = HOOKS

SOURCE = r'''/* Inert board hooks of the iceland bring-up kernel (build-board-hooks-iceland.py).
 * Strong definitions: weak ones leave chained-fixup imports that XnuPrelink refuses.
 * arm64_platform_sleep_hook is deliberately absent: iceland-platform-sleep.patch
 * defines it in the kernel (a stub here would be a duplicate symbol). */

/* ArmCpu installs its PSCI idle hooks here when the matching kernel arguments
 * select them (armcpu-psci-idle); NULL keeps the idle path of the unmodified kernel. */
void *arm64_platform_idle_enter_hook = 0;   /* boolean_t (*)(cpu_id_t, boolean_t, boolean_t (*)(void)) */
void *arm64_platform_idle_resume_hook = 0;  /* void (*)(cpu_id_t) */

/* psciIdleEnter() policy inputs, all read through &sym guards; 0 = panel on,
 * no external display, system awake, no active GPU render -> idle stays in WFI. */
volatile unsigned int native_legacy_panel_off = 0;
volatile unsigned int native_external_display_active = 0;
volatile unsigned int sheng_system_sleeping = 0;
_Bool sheng_sched_has_active_gpu_render(void) { return 0; }

/* IcelandBatteryProbe telemetry (putU32 of idle/sleep counters nothing
 * increments on this board) and the IcelandDwc3 host-mode hold (a no-op:
 * the idle power-down is never armed, so holding it is a no-op). */
volatile unsigned long long armcpu_psci_idle_entries[8] = {0};
volatile unsigned int armcpu_psci_idle_fails[8] = {0};
void armcpu_psci_idle_hold(unsigned int bit, _Bool hold) { (void)bit; (void)hold; }
volatile unsigned int armcpu_sleep_psci_entries = 0;
volatile unsigned int armcpu_sleep_psci_depth = 0;

/* AppleKeyStoreState mode queries: 0 = "not forced", which makes the callers
 * fall through to their built-in XNU_TARGET_OS_OSX defaults instead of
 * latching the probe's workaround paths. The detail tap is a diagnostics
 * counter on sheng; a no-op just drops it. */
int native_aks_per_user_not_found(void) { return 0; }
int native_aks_soft_screen_lock(void) { return 0; }
void native_aks_call_detail(unsigned int selector, unsigned int scalar_in_count,
                            unsigned long long scalar_in0, int result)
{
    (void)selector; (void)scalar_in_count; (void)scalar_in0; (void)result;
}

/* GopFramebuffer NativeGOPPresenter -> legacy-display plumbing. The device
 * dp/NativeLegacyDisplay.cpp predates the 9c23b50 split and has no presenter
 * plumbing to bind into; no-ops keep offer/waitSwap on the CPU-copy path it
 * already implements (the presenter treats the bind/delivery as done). */
void native_legacy_gpu_bind(void *display, void *presenter) { (void)display; (void)presenter; }
__attribute__((visibility("hidden"))) void native_legacy_gpu_delivered(void *display) { (void)display; }

/* Adreno740 NativeAdrenoPublish runCore: the sheng AMP scheduler's GPU-client
 * note (a scheduling hint; the thread keeps its normal priority) — the same
 * no-op the liuliujustin8-ly iceland fork ships for exactly this reason. */
void sheng_sched_note_gpu_client_thread(void) {}

/* RamBlock readv fast path: report success (0) without coalescing; callers
 * treat 0 as success and the sequential-read path already delivered the data. */
int native_ufs_store_readv(const void *runs, unsigned int count) { (void)runs; (void)count; return 0; }

/* OSKext PGO-instrumented-kext runtime (llvm_profile): no instrumented kext
 * ships in this build, so 0-size / failure is inert. Signatures follow LLVM's
 * InstrProfiling internal buffer API (boundary pairs per section). */
unsigned long long __llvm_profile_get_size_for_buffer_internal(
    const void *data_begin, const void *data_end,
    const void *counters_begin, const void *counters_end,
    const void *bitmap_begin, const void *bitmap_end,
    const void *names_begin, const void *names_end,
    const void *vtable_begin, const void *vtable_end,
    const void *vnames_begin, const void *vnames_end)
{
    (void)data_begin; (void)data_end; (void)counters_begin; (void)counters_end;
    (void)bitmap_begin; (void)bitmap_end; (void)names_begin; (void)names_end;
    (void)vtable_begin; (void)vtable_end; (void)vnames_begin; (void)vnames_end;
    return 0;
}

int __llvm_profile_write_buffer_internal(
    void *buffer,
    const void *data_begin, const void *data_end,
    const void *counters_begin, const void *counters_end,
    const void *bitmap_begin, const void *bitmap_end,
    const void *names_begin, const void *names_end)
{
    (void)buffer; (void)data_begin; (void)data_end; (void)counters_begin;
    (void)counters_end; (void)bitmap_begin; (void)bitmap_end;
    (void)names_begin; (void)names_end;
    return -1;
}
'''

source = OUT / 'BoardHooks.c'
source.write_text(SOURCE)
obj = OUT / 'BoardHooks.o'

# The runner has no xcrun: replay the cross clang invocation from a compile
# record the kernel pass already wrote (same recipe trick as
# build-iceland-adreno840.py), keeping only -target/-isysroot/-arch.
recipe_path = Path.cwd() / 'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT/IOPlatformExpert.cpo.json'
rec = json.loads(recipe_path.read_text().strip().rstrip(','))
cmd = [rec['arguments'][0]]
for idx, tok in enumerate(rec['arguments']):
    if tok in ('-target', '-isysroot', '-arch') and idx + 1 < len(rec['arguments']):
        cmd += [tok, rec['arguments'][idx + 1]]
    elif tok.startswith('--target='):
        cmd.append(tok)
cmd += ['-x', 'c', '-ffreestanding', '-fno-common', '-fno-stack-protector',
        '-mno-implicit-float', '-O2', '-Wall', '-Werror', '-c', str(source), '-o', str(obj)]
subprocess.run(cmd, check=True, cwd=rec['directory'])
check_object(obj.read_bytes(), 'BoardHooks.o')

archive = OUT / 'libBoardHooks.a'
archive.unlink(missing_ok=True)

# Run 36: the LLVM prefix (/opt/unixnu-linux/llvm/bin, where the kernel recipe's
# clang lives) installs the clang tools but NO llvm-ar/llvm-nm, and there is no
# plain `ar` there either (FileNotFoundError was the run's only fatal error — the
# 17-undefined bootstrap make failure before it is the tolerated compile-records
# pass). The cctools linker suite IS installed at CommandLineTools/usr (ar and
# nm among them, cctools-1030.6.3), so resolve in that order, first hit wins.
tool_dir = Path(rec['arguments'][0]).parent
CLT = Path('/opt/unixnu-linux/CommandLineTools/usr/bin')


def find_tool(kind):
    for cand in (tool_dir / f'llvm-{kind}', tool_dir / kind, CLT / kind):
        if cand.exists():
            return cand
    whiched = shutil.which(f'llvm-{kind}') or shutil.which(kind)
    if whiched:
        return Path(whiched)
    raise SystemExit(f'no {kind} anywhere (looked in {tool_dir}, {CLT}, PATH)')


ar = find_tool('ar')
subprocess.run([str(ar), 'rcs', str(archive), str(obj)], check=True)
# nm prints Mach-O symbol names: the C identifier with ONE leading underscore
# appended (C `foo` -> `_foo`; C `__llvm_profile_get_size_...` ->
# `___llvm_profile_get_size_...`). Strip exactly that one underscore so the
# HOOKS entries compare as plain C identifiers.
nm = find_tool('nm')
symbols = {tok[1:] if tok.startswith('_') else tok for line in
           subprocess.check_output([str(nm), str(archive)], text=True).splitlines()
           if line.strip() and (tok := line.split()[-1])}
missing = [name for name in NM_HOOKS if name not in symbols]
if missing:
    raise SystemExit('board hooks archive lacks: ' + ', '.join(missing))
(OUT / 'build-report.json').write_text(json.dumps({
    'archive': archive.name, 'target': TRIPLE,
    'sha256': __import__('hashlib').sha256(archive.read_bytes()).hexdigest(),
    'symbols': HOOKS}, indent=2) + '\n')
print(f'PASS: {len(HOOKS)} inert board hooks ({TRIPLE}) -> {archive}')
