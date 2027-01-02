#!/usr/bin/env python3
"""Build the whole toolchain from the pinned compiler in boot/coreclr and verify it.

    build/bootstrap.py [--quick] [--no-comparison] [--update-boot] [--no-cache] [--output DIR] [--boot DIR] [--references DIR]

Steps (each logs to <output>/logs/<step>.log):
  1. platform: the C# platform adapter (platform/) from source, into a copy of boot
  2. compiler: that copy -> stage 1 -> stage 2 (runtime, compiler, macros, ncc), stage 2 checked by rebuilding itself
  3. nitra:    Nitra runtime/grammar/compiler built by the new compiler, native bootstrap = boot/coreclr
  4. tools:    scripting (nscript) and the language server
  5. tests:    every suite under tests/ (--quick: the fast ones only; --no-comparison: skip the 72-case differential)
With --update-boot, boot/coreclr is replaced by the result, but only when every step passed.
A compile whose inputs did not change is reused from ~/.cache/nemerle/build (build/buildcache.py); --no-cache
compiles everything again.
"""
import argparse
import filecmp
import os, pathlib, re, shutil, subprocess, sys, time
from tooling import artifact_path, remove_readonly_tree

repo = pathlib.Path(__file__).resolve().parents[1]
build, tests = repo / 'build', repo / 'tests'


def default_references():
    """The newest Microsoft.NETCore.App.Ref pack next to the dotnet on PATH (falls back to boot/coreclr/references)."""
    dotnet = shutil.which('dotnet')
    if dotnet:
        packs = pathlib.Path(dotnet).resolve().parent / 'packs/Microsoft.NETCore.App.Ref'
        versions = sorted(packs.glob('10.*/ref/net10.0'), key=lambda p: [int(x) for x in re.findall(r'\d+', p.parent.parent.name)])
        if versions: return versions[-1]
    return repo / 'boot/coreclr/references'


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument('--boot', type=pathlib.Path, default=repo / 'boot/coreclr', help='pinned toolchain to start from')
p.add_argument('--references', type=pathlib.Path, help='.NET 10 reference assemblies (default: the installed ref pack)')
p.add_argument('--output', type=pathlib.Path, default=repo / 'out/bootstrap', help='where the new toolchain goes')
p.add_argument('--quick', action='store_true', help='fast suites only (no Nitra suites, no differential)')
p.add_argument('--no-comparison', action='store_true', help='skip the Nitra differential (the slowest suite)')
p.add_argument('--update-boot', action='store_true', help='replace boot/coreclr with the result when everything passed')
p.add_argument('--no-cache', action='store_true', help='compile everything again (no reuse of unchanged compiles)')
p.add_argument('--jobs', type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)),
               help='test suites run at once (default: half the processors, at most 8; 1 runs them in order)')
p.add_argument('--fresh-compilers', action='store_true',
               help="start a compiler for every test program (default: the suites' small programs share open ones, tests/warm_compiler.py)")
p.add_argument('--build-only', action='store_true', help='build the toolchain and tools without running the test suites (installer performs smoke checks)')
a = p.parse_args()
if a.no_cache: os.environ['NEMERLE_BUILD_CACHE'] = 'off'   # (read by every build step it starts)
if a.build_only and a.update_boot:
    p.error('--build-only cannot be combined with --update-boot; replacing the bootstrap requires the test suites')
boot = a.boot.resolve()
refs = (a.references or default_references()).resolve()
out = a.output.resolve()
toolchain, logs = out / 'toolchain', out / 'logs'
if out.exists(): remove_readonly_tree(out)
logs.mkdir(parents=True)
print('boot:', boot, '\nreferences:', refs, '\noutput:', out, flush=True)
failures, scratch = [], []


def step(name, command, env=None, required=True):
    """Run one script; its log goes to logs/<name>.log. Returns the log text."""
    started = time.time()
    log = logs / (name + '.log')
    with open(log, 'w') as f:
        rc = subprocess.run([str(c) for c in command], cwd=repo, stdout=f, stderr=subprocess.STDOUT,
                            env=dict(os.environ, **(env or {}))).returncode
    text = log.read_text(errors='replace')
    scratch.extend(re.findall(r'/tmp/nemerle-[\w.-]+', text))
    passes = [l for l in text.splitlines() if l.startswith('PASS')]
    skipped = rc == 77 and not required
    status = 'SKIP' if skipped else 'ok' if rc == 0 else 'FAILED'
    print('%-22s %-6s %5.0fs  %s' % (name, status, time.time() - started, (passes[-1][:90] if passes else '')), flush=True)
    if rc != 0 and not skipped:
        failures.append(name)
        print('   see', log, flush=True)
        if required: finish()
    return text


def finish():
    for path in set(scratch):
        path = pathlib.Path(path)
        # Only logs' /tmp children are disposable. A caller or test can supply
        # a path under another TMPDIR; walking its parents never reaches /tmp.
        if pathlib.Path('/tmp') not in path.parents:
            continue
        while path.parent != pathlib.Path('/tmp'): path = path.parent
        # Build logs can mention the caller's own --output/--boot paths.
        # Those are not disposable scratch directories, even under /tmp.
        if any(path == keep or path in keep.parents for keep in (out, boot, refs)):
            continue
        shutil.rmtree(path, ignore_errors=True)
    if failures:
        print('\nFAILED:', ', '.join(failures)); sys.exit(1)
    if a.update_boot:
        target = repo / 'boot/coreclr'
        keep = [f for f in toolchain.iterdir()
                if f.name in ('references', 'netstandard2.0') or f.suffix in ('.dll', '.nitrametadata', '.nitrametadata2', '.exe', '.json', '.txt', '.rtf', '.png')
                or f.name in ('ncc', 'nscript')]
        keep = [f for f in keep if not f.name.endswith('-STATUS.json') and not f.name.startswith('_N_')]
        remove_readonly_tree(target); target.mkdir()
        for f in keep:
            (shutil.copytree if f.is_dir() else shutil.copy2)(f, target / f.name)
        print('\nboot/coreclr updated from', toolchain)
    print('\n' + ('Build completed (test suites skipped). Toolchain:' if a.build_only else 'All steps passed. Toolchain:'), toolchain)
    sys.exit(0)


py = sys.executable
# 1. The CLR platform adapter (platform/*.cs, C#, independent of Nemerle) is built first into a copy of boot, so the
#    compiler stages compile against the platform API of this source tree.
seed = out / 'seed'
shutil.copytree(boot, seed)
# Repair a non-Windows CodeDOM only in the disposable bootstrap seed.
if os.name == 'nt':
    from windows_codedom import ensure_windows_codedom
    ensure_windows_codedom(seed)
step('platform', [py, build / 'build-coreclr-platform.py', '--toolchain', seed, '--references', refs])
# 2. compiler, two stages from the seed
compiler_command = [py, build / 'build-coreclr-toolchain.py', '--bootstrap', seed, '--references', refs]
pinned_compiler = repo / 'boot/coreclr/Nemerle.Compiler.dll'
if pinned_compiler.is_file() and filecmp.cmp(seed / 'Nemerle.Compiler.dll', pinned_compiler, shallow=False):
    # The pinned compiler needs the macros shipped with it for stage one.
    # Match the compiler by content because the installer copies the seed.
    compiler_command += ['--early-macros', seed / 'Nemerle.Macros.dll']
text = step('compiler', compiler_command)
stage2 = artifact_path(text, 'Verified CoreCLR source toolchain: ').parent
shutil.copytree(stage2, toolchain)
if not (toolchain / 'references').exists(): shutil.copytree(boot / 'references', toolchain / 'references')
# 3. Nitra, built by the new compiler; the previous Nitra compiler (boot) generates its grammars
text = step('nitra', [py, build / 'build-nitra-core.py', '--snapshot', 'Nitra', '--bootstrap', toolchain,
                      '--native-bootstrap', boot, '--references', refs])
nitra = artifact_path(text, 'Bootstrap artifacts (not an integrated grammar toolchain): ')
for f in nitra.glob('Integrated.*'): shutil.copy2(f, toolchain / f.name)
# 4. tools
shutil.copy2(repo / 'doc/assets/logo/nemerle-128.png', toolchain / 'nemerle-icon.png')  # the runtime package's icon
step('runtime-netstandard', [py, build / 'build-netstandard-runtime.py', '--toolchain', toolchain])
step('scripting-build', [py, build / 'build-scripting.py', '--toolchain', toolchain, '--references', toolchain / 'references'])
step('lsp-build', [py, build / 'build-language-server.py', '--toolchain', toolchain, '--references', refs, '--output', out / 'lsp'])
step('vscode-build', [py, build / 'build-vscode-extension.py', '--server', out / 'lsp', '--references', toolchain / 'references',
                      '--output', out])
# 5. tests (a failing suite is reported, the others still run)
T, R = toolchain, refs
suites = [
    ('file-modules', ['check-file-modules.py', T / 'ncc.exe', '--runtime', 'dotnet', '--target-references', R]),
    # Fast, independently reported .n/.ns lexical-binding regression suite.
    # The JSON artifact is retained in out/bootstrap/reports, with the full
    # command output in the normal out/bootstrap/logs/def-shadowing.log.
    ('def-shadowing', ['check-def-shadowing.py', '--toolchain', T, '--references', R,
                       '--report', out / 'reports/def-shadowing.json']),
    ('source-resolution', ['check-source-resolution.py', '--toolchain', T, '--references', R]),
    ('logical-modules', ['check-logical-modules.py', '--toolchain', T, '--references', R]),
    ('projects', ['check-projects.py', '--toolchain', T]),
    ('targets', ['check-targets.py', '--toolchain', T]),
    ('debugger', ['check-debugger.py', '--toolchain', T]),
    ('installers', ['check-installers.py']),
    ('build-tooling', ['check-build-tooling.py']),
    ('windows-install-policy', ['check-windows-install.py']),
    ('file-icons', ['check-file-icons.py']),
    ('runtime-only', ['check-runtime-only.py', '--compiler', T / 'ncc.exe', '--references', T / 'references']),
    ('grammar-regressions', ['check-grammar-regressions.py', '--toolchain', T, '--references', R]),
    ('classic', ['check-classic.py', '--toolchain', T, '--references', R]),
    ('indentation', ['check-indentation.py', '--toolchain', T, '--references', R]),
    ('scripting', ['check-scripting.py', '--toolchain', T, '--references', T / 'references']),
    ('script-imports', ['check-script-imports.py', '--toolchain', T, '--server', out / 'lsp/nemerle-lsp']),
    ('type-flow', ['check-type-flow.py', '--toolchain', T]),
    ('pseudo-declarations', ['check-pseudo-declarations.py', '--toolchain', T]),
    ('generic-access-discovery', ['check-generic-access-discovery.py', '--toolchain', T]),
    ('kind-boundaries', ['check-kind-boundaries.py', '--toolchain', T]),
    ('kinds-incremental', ['check-kinds-incremental.py', '--toolchain', T]),
    ('macro-zones', ['check-macro-zones.py', '--toolchain', T, '--server', out / 'lsp/nemerle-lsp']),
    ('extension-record', ['check-extension-record.py', '--toolchain', T]),
    ('language-runtime', ['check-language-runtime.py', '--toolchain', T]),
    ('ownership', ['check-ownership.py', '--toolchain', T]),
    ('immutable-policies', ['check-immutable-policies.py', '--toolchain', T]),
    ('ownership-resources', ['check-ownership-resources.py', '--toolchain', T]),
    ('ownership-contracts', ['check-ownership-contracts.py', '--toolchain', T]),
    ('borrowed-projections', ['check-borrowed-projections.py', '--toolchain', T]),
    ('ownership-fields', ['check-ownership-fields.py', '--toolchain', T]),
    ('field-access', ['check-field-access.py', '--toolchain', T]),
    ('ownership-dispatch', ['check-ownership-dispatch.py', '--toolchain', T]),
    ('snapshots', ['check-snapshots.py', '--toolchain', T]),
    ('snapshots-incremental', ['check-snapshot-incremental.py', '--toolchain', T]),
    ('cell-references', ['check-cell-references.py', '--toolchain', T]),
    ('nonlocal-references', ['check-nonlocal-references.py', '--toolchain', T]),
    ('synchronization', ['check-synchronization.py', '--toolchain', T]),
    ('effect-formulas', ['check-effect-formulas.py', '--toolchain', T]),
    ('effects', ['check-effects.py', '--toolchain', T]),
    ('interactions', ['check-interactions.py', '--toolchain', T]),
    ('effect-coroutines', ['check-effect-coroutines.py', '--toolchain', T]),
    ('effect-types', ['check-effect-types.py', '--toolchain', T]),
    ('effect-diagnostics', ['check-effect-diagnostics.py', '--toolchain', T]),
    ('source-effects-dll', ['check-source-effects-dll.py', '--toolchain', T]),
    ('source-callables', ['check-source-callables.py', '--toolchain', T]),
    ('native-effect-boundaries', ['check-native-effect-boundaries.py', '--toolchain', T]),
    ('resumable-dispatch', ['check-resumable-dispatch.py', '--toolchain', T]),
    ('resumable-dispatch-dll', ['check-resumable-dispatch.py', '--toolchain', T, '--dll']),
    ('resumable-dispatch-external', ['check-resumable-dispatch.py', '--toolchain', T, '--dll', '--external-implementation']),
    ('facilities-composition', ['check-facilities-composition.py', '--toolchain', T]),
    ('freshness-incremental', ['check-freshness-incremental.py', '--toolchain', T]),
    ('freshness-field-incremental', ['check-freshness-incremental.py', '--toolchain', T, '--field-initializer']),
    ('effects-incremental', ['check-effects-incremental.py', '--toolchain', T]),
    ('effect-scaling', ['check-effect-scaling.py', '--toolchain', T]),
    ('extend', ['check-extend.py', '--toolchain', T]),
    ('extensions', ['check-extensions.py', '--toolchain', T]),
    ('casts', ['check-casts.py', '--toolchain', T, '--references', R]),
    ('pascal', ['check-pascal.py', '--toolchain', T, '--references', R]),
    ('effect-ownership', ['check-effect-ownership.py', '--toolchain', T]),
    ('function-borrows', ['check-function-borrows.py', '--toolchain', T]),
    ('region-effects', ['check-region-effects.py', '--toolchain', T]),
    ('borrow-holders', ['check-borrow-holders.py', '--toolchain', T]),
    ('slot-policies', ['check-slot-policies.py', '--toolchain', T]),
    ('logic-races', ['check-logic-races.py', '--toolchain', T]),
    ('claims', ['check-claims.py', '--toolchain', T]),
    ('claims-objects', ['check-claims-objects.py', '--toolchain', T, '--references', R]),
    ('claims-sets', ['check-claims-sets.py', '--toolchain', T, '--references', R]),
    ('match', ['check-match.py', '--toolchain', T]),
    ('call-frames', ['check-call-frames.py', '--toolchain', T]),
    ('crashes', ['check-crashes.py', '--toolchain', T]),
    ('prover-neutral', ['check-prover-neutral.py', '--toolchain', T, '--references', R]),
    ('claims-incremental', ['check-claims-incremental.py', '--toolchain', T, '--references', R]),
    ('split-borrows', ['check-split-borrows.py', '--toolchain', T]),
    ('rule-parts', ['check-rule-parts.py', '--toolchain', T]),
    ('function-contracts', ['check-function-contracts.py', '--toolchain', T]),
    ('alias-origins', ['check-alias-origins.py', '--toolchain', T]),
    ('proofs', ['check-proofs.py', '--toolchain', T]),
    ('corners', ['check-corners.py', '--toolchain', T, '--references', R]),
    ('index-range', ['check-index-range.py', '--toolchain', T]),
    ('dynamic', ['check-dynamic.py', '--toolchain', T, '--references', R]),
    ('csharp-interop', ['check-csharp-interop.py', '--toolchain', T, '--references', R]),
    ('reverse-interop', ['check-reverse-interop.py', '--toolchain', T, '--references', R]),
    ('folder-modules', ['check-folder-modules.py', '--toolchain', T, '--references', R]),
    ('runtime-compilation', ['check-runtime-compilation.py', '--toolchain', T, '--references', T / 'references']),
    ('codedom', ['check-codedom.py', '--toolchain', T, '--references', R]),
    ('captured-delegate', ['check-captured-delegate.py', '--toolchain', T, '--references', R]),
    ('debug-resources', ['check-coreclr-debug-resources.py', '--toolchain', T, '--references', R]),
    ('coreclr-probe', ['probe-coreclr.py', '--compiler', T, '--support', T]),
    ('language-server', ['check-language-server.py', '--server', out / 'lsp/nemerle-lsp']),
    ('vscode-extension', ['check-vscode-extension.py', '--vsix', out / 'nemerle-0.2.0.vsix']),
]
if not a.quick:
    suites += [
        ('parallel-typing', ['check-parallel-typing.py', '--toolchain', T, '--references', R]),
        ('incremental', ['check-incremental.py', '--toolchain', T, '--references', R]),
        ('nitra-syntax', ['check-nitra-syntax.py', '--toolchain', T, '--references', R]),
        ('nitra-structures', ['check-nitra-structures.py', '--toolchain', T, '--references', R]),
        ('nitra-core', ['check-nitra-core.py', '--toolchain', T, '--references', R, '--native-core', T]),
        ('native-source', ['check-native-source.py', '--toolchain', T, '--references', R, '--native-core', T]),
        ('native-dialect', ['check-native-source.py', '--toolchain', T, '--references', R, '--native-core', T,
                            '--checks', 'NitraDialectChecks.cs']),
        ('native-output', ['check-native-output.py', '--toolchain', T, '--references', R, '--native-core', T]),
        ('scripting-nuget', ['check-scripting-nuget.py', '--toolchain', T, '--references', T / 'references']),
        ('script-kinds', ['check-script-kinds.py', '--toolchain', T, '--references', R]),
        ('continuation', ['check-continuation.py', '--toolchain', T, '--references', R]),
        ('book', ['check-book.py', '--toolchain', T, '--references', R]),
        ('book-variants', ['check-book-variants.py', '--toolchain', T, '--references', R]),
        ('script-book-usage', ['check-script-book-usage.py', '--toolchain', T]),
    ]
    if not a.no_comparison:
        suites.append(('nitra-comparison', ['check-nitra-comparison.py', '--toolchain', T, '--references', R,
                                            '--no-benchmarks', '--timeout', '120', '--output', out / 'comparison.json']))
def run_suite(name, command):
    env = {'NITRA_VERIFY': '1'} if name == 'nitra-comparison' else {}
    if not a.fresh_compilers:
        env.update(NEMERLE_WARM_COMPILER='1',
                   PYTHONPATH=os.pathsep.join([str(tests / 'warm'), *filter(None, [os.environ.get('PYTHONPATH')])]))
    step(name, [py, tests / command[0], *command[1:]], env=env,
         required=False)

# The suites are independent (each in a folder of its own; the build cache writes through a rename), so they run
# several at once, the longest first; those that drive a program of the machine (an editor, a debugger, an installer
# into the user's places) run alone, after.
alone = {'installers', 'vscode-extension', 'debugger'}
longest = ['book-variants', 'book', 'nitra-comparison', 'casts', 'continuation', 'file-modules', 'def-shadowing', 'type-flow', 'corners',
           'incremental', 'pascal', 'parallel-typing']
chosen = [] if a.build_only else suites
together = sorted((s for s in chosen if s[0] not in alone), key=lambda s: longest.index(s[0]) if s[0] in longest else len(longest))
if a.jobs > 1:
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=a.jobs) as pool:
        for f in [pool.submit(run_suite, name, command) for name, command in together]: f.result()
else:
    for name, command in together: run_suite(name, command)
for name, command in chosen:
    if name in alone: run_suite(name, command)
finish()
