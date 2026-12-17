# Language facilities implementation status

## Current verified checkpoint

### Commit checkpoint after source-102 build

Source 102 completes its paired development compiler, macros, CLI and scripting
build (`out/facilities-integration-build-102.log`). Its new composition tests
are running in `out/facilities-composition102.log`. The subsequent source-103
coroutine-body changes remain unbuilt and unvalidated at this checkpoint.
They are included as work in progress, not as passing implementation evidence.

The source-98 83-gate acceptance continuation has terminated nonzero. Its
remaining failures include a book-script variant's 120-second timeout,
debugger-visible `_N_protected_operand_...` temporaries in an async frame,
installer dependency downloads blocked by sandbox DNS, and the extension's
runtime discovery/startup check reporting no .NET 10 runtime. The debugger
visibility failure is a concrete outstanding regression. The other failures
need controlled rechecks; they are not established compiler semantic failures.
Original logs and earlier rechecks remain in
`out/facilities-bootstrap98-acceptance/`. Full acceptance is not green and
the language-facilities plan remains incomplete. No tracked bootstrap binary
has been replaced.

Latest source-101 evidence: the complete paired synchronization, borrowed
projection (90 outcomes), C# interop, reverse interop and composition suites
pass. The complete scripting suite also passes its recorded deadline recheck;
the initial timeout and successful recheck are both retained. Both compiler
stages of full bootstrap 101 pass, followed by 193 executable book examples,
381 book variants, 129 cast checks and the Nitra differential comparison.
Its remaining acceptance gates are still running. These results do not prove
completion of the remaining boundary audit or authorize a completion claim.

The coroutine boundary audit now has concrete source/script failures on paired
101 (`out/facilities-coroutine101-controls.log`): async and iterator methods
calling an inferred closed handler, and methods containing a local handler,
are rejected with an enclosing-continuation-label diagnostic. Ordinary async
control cases and calls through an explicit closed effect mask pass. Source
102 stages recognition of direct handler resumptions during call-graph
collection, with async/iterator composition regressions; its isolated paired
build is active. This correction is not yet execution-validated and does not
claim to implement arbitrary CLR frame capture.

Source 103 separately stages native lowering of closed handlers inside
compiler-marked coroutine bodies. It retains CLR dispatch jumps and lowers
the handled computation within its segment, with source/script composition
cases for a handler after `await` and a handler used as an iterator item.
Its 5643 tracked inputs are frozen in `out/facilities103-sources.json`; it has
not yet been built or executed. Source 102's earlier isolated build remains
live and unchanged.

The source-98 build-tooling gate exposes an independent orchestration bug:
cleanup walks parents forever for a scratch path outside `/tmp`. A worktree
guard now ignores paths outside that disposable root; all 15 tooling checks
pass with workspace `TMPDIR`, including a new filesystem-root regression.
The original 7200-second timeout remains preserved alongside the source-fix
recheck in `out/facilities-bootstrap98-acceptance/rechecks.json`. Frozen
bootstraps retain their original inputs and do not contain this correction.

Source-101 parallel-typing acceptance passes the complete runtime IL/metadata
comparison, then its parallel compiler compile exceeds the fixed 1200-second
deadline (`out/facilities-self-bootstrap-101/logs/parallel-typing.log`). This
does not establish an assembly mismatch. The current test adds an explicit
`--compile-timeout` option while preserving its 1200-second default and all
comparison checks. A full longer-deadline compiler comparison remains required;
no successful recheck is claimed yet.

The plan remains incomplete; nothing has been pushed and tracked bootstrap
binaries remain unchanged. Current commits include `0911c84` (private exclusive
storage), `e770142` (private storage backend) and `f1af328` (volatile storage).

Candidate 91 passes all 35 facilities suites in
`out/facilities-acceptance91/results.json`, including scripting, native masks,
private storage and the complete effect/kind/ownership matrices. Candidate 86
also completes all 35 suites. Earlier full file-module and incremental
acceptance on candidate 82 exit zero. The incremental check proves unchanged/body-edit
IL and diagnostic equivalence, actual reuse, spliced-compiler execution and
complete declaration-edit invalidation. The full synchronization suite, 191
executable book examples and 375 book variants pass on the corresponding probe.

Full bootstrap 92 passes both compiler stages, all Nitra stages, portable
runtime, scripting, LSP and VSIX builds, all 192 book examples, all 378 book
variants and 129 source/script/indentation cast checks. The remaining acceptance
gates are still running. Its frozen core matches
committed candidate 91 and does not include the new getter-origin work. Earlier
bootstrap 83's approved editor packaging retry and bundled-server initialization
test both pass; those do not replace current-toolchain editor acceptance.

Candidate 91 passes private shared/exclusive field mutation, rebinding, managed
addresses, generic owners and volatile storage in source and scripts. Its
source-removed DLL checks preserve those operations while keeping storage
entries hidden and rejecting overlapping loans. The three current facilities
chapter examples and nine script/parallel/incremental variants pass. The complete
borrowed-projections suite also exits zero. Broader borrowed origins,
resumable CLR signature/construction and async/iterator boundaries, final
current-source acceptance and the push remain incomplete.

Paired candidate 98 passes all 90 borrowed-projection outcomes, including the
30 getter source/script checks and all four DLL scenarios. Its nested-name
metadata correction passes the unchanged incremental producer/source-removed
consumer case. The four facilities-chapter examples and all 12 script/parallel/
incremental variants also pass on this paired toolchain.

Full source-98 bootstrap passes both compiler stages, all Nitra stages, portable
runtime, scripting and LSP builds. Editor packaging initially fails at a sandbox
dependency download; its approved network retry passes. The complete bootstrap
83-gate test list is now running against that built image without restarting or
overwriting it (`out/facilities-bootstrap98-acceptance/`). Its acceptance source
snapshot matches all 534 compiler/build/runtime inputs and includes the new book
example and a Nitra fixture reference-binding migration. Final acceptance and
the overall plan remain incomplete.

Early acceptance rechecks are retained separately in `rechecks.json`, preserving
the original failed logs. All 62 project checks pass outside the sandbox after
its NuGet mutex restriction; 23 target checks pass on a network-enabled retry
(Android references remain unavailable and .NET 8 execution lacks a runtime).
The PowerShell installer-policy gate, initially unavailable, passes with a
verified portable runtime, including CodeDOM repair and failed-upgrade
preservation. The 65 type-flow cases also pass in the main acceptance run.

The original synchronization plan explicitly calls for auditing ref-returning
multicast delegates separately. That audit now has a deterministic failing
probe on paired 98: a single CLR callback receives its array root, but two
callbacks report `01` instead of `11`
(`out/facilities-multicast-ref-return-baseline/run.log`). The expanded probe
also reproduces a null-reference crash when an earlier callback returns a null
managed reference and the multicast result is used as a value; CLR semantics
discard that earlier address without loading through it.

Source 100 stages typed per-target handoffs for this combined path. Earlier
addresses are captured only in nonescaping managed-pointer locals and discarded;
the last invocation remains a direct address-producing call, with a value load
only when the source needs a value. No new runtime API or manual memory release
is introduced. The staged source/script regression covers single/multiple
targets, earlier null references, exceptions, evaluation once, instance targets
and readonly results. Its 534 frozen inputs are in
`out/facilities100-input-sources.json`; the paired build is active in
`out/facilities-integration-build-100.log`. Source 99 retains the earlier
address-only correction for comparison. Its source-built compiler passes both
focused source/script address tests using paired-98 support
(`out/facilities-multicast99-preflight.log`), including all six callback modes.
The complete paired builds and the combined source-100 value/readonly tests
remain pending.
The source-98 acceptance run remains a baseline, not final proof for source 100.

Source 100's isolated source execution prints the expected results for all
twelve writable callback scenarios before the final readonly-return scenario
fails (`out/facilities-multicast100-preflight.log`); script execution has not
been reached in that run. Emitted IL shows
`ldobj int32` before a store to an `int32&` temporary: T4 requests a writable
source address even for an internal capture of a readonly returned reference.
Source 101 adds a separate internal managed-reference capture request, retaining
the original source lvalue/writability checks. The regression additionally
requires source and script writes through readonly callback returns to fail.
Its 534 inputs are frozen in `out/facilities101-input-sources.json`; the paired
build is running in `out/facilities-integration-build-101.log`. The readonly
correction and combined final tests are not yet execution-validated.

Source 101's compiler stage subsequently builds. Its isolated image using
paired-98 support passes all thirteen address/value/readonly callback modes
as source and script, plus both readonly-write rejection checks
(`out/facilities-multicast101-preflight.log`). Complete paired execution and
the broader synchronization/CLR interop suites are still pending. A new full
5643-input bootstrap snapshot matches all 534 source-101 core hashes and is
running in `out/facilities-self-bootstrap-101.log`, with portable PowerShell
and approved dependency-download access. No tracked bootstrap binary is changed.

Paired candidate 101 subsequently passes the complete focused source/script
callback test, including all thirteen modes and both readonly-write rejections
(`out/facilities-multicast101-targeted.log`). The full synchronization, C# and
reverse interop, composition, scripting and borrowed-projection suites are now
running together against that immutable image in `out/facilities-regression101/`.
The source-101 full bootstrap remains active separately.

The paired-101 C# interop, reverse interop and composition suites pass. Its
combined scripting suite stops at the complete embedded harness's 180-second
deadline before CLI checks begin (`out/facilities-regression101/scripting.log`).
An unchanged full-suite rerun with the existing configurable 600-second harness
deadline records elapsed time in `out/facilities-scripting101-deadline-probe.log`.
That probe is still active; no compiler regression or timeout-default change is
claimed from the deadline alone. Full synchronization and borrowed projections
are also still running in the regression matrix.

The unchanged full scripting rerun completes successfully in 411.22 seconds,
including embedded APIs, CLI/parity, imports, and artifact execution without the
compiler/macros/SDK. Its configured embedded deadline is 600 seconds. The
original 180-second timeout remains in the regression logs; the successful
recheck is recorded in `out/facilities-regression101/rechecks.json`. No compiler
or timeout-default change was made to obtain this result.

Paired candidate 101 also completes all 90 borrowed-projection outcomes
(`out/facilities-regression101/borrowed-projections.log`). Together with the
successful scripting recheck, five of its six regression suites have passing
evidence; the complete synchronization suite remains active. The source-98
83-gate reference run has passed 26 gates, including ownership fields, with
its early environment rechecks retained separately.

The full paired-101 synchronization suite subsequently passes, including all
ordinary cases, ref-return multicast/readonly checks, cross-DLL root coordination
and C# runtime-only masks (`out/facilities-regression101/synchronization.log`).
All six regression suites now have passing evidence after applying the recorded
successful scripting deadline recheck. The original matrix exit remains nonzero
because its initial timeout is preserved; `results.json` plus `rechecks.json`
provide the complete record. Full bootstrap acceptance and the original-plan
completion audit are still pending.

## Historical checkpoints 71–75

Latest committed checkpoints include `782d6a6` (embedded harness deadline),
`4057c15` (generic native masks), `a944477` (script mask state) and `fea7bec`
(closed native masks), following the qualified receiver and editor/Nitra fixes.
The complete plan is **not done** and has not been pushed. No tracked bootstrap
binaries have been replaced.

Paired 71 passes all **34 acceptance suites** in
`out/facilities-acceptance71/results.json`, including the complete 65-case
source/script type-flow checks. Its full self-bootstrap passes both compiler
stages, all four Nitra stages, portable runtime, scripting and LSP. It stops at
the network-dependent VSIX packaging step; a separately approved packaging retry
passes, but the normal full bootstrap test phase has not run. The editor passes
97 protocol checks; VSIX contents/startup and Python book rendering also pass.

Current uncommitted source 72 addresses a closed native effect-mask boundary:
a function that fully handles an operation and returns ordinary data must remain
callable from constructors and native ref/out wrappers. Its compiler has built;
all 11 source/script regressions and DLL/C# checks pass on the paired toolchain
(`out/facilities-native-effect-boundaries72-paired.log`). Unknown callback rows,
escaping operations and callable factories must retain effect-aware transport.
The complete source-72 paired build passes. Full bootstrap 73 is running from
frozen inputs with the same core sources and the corrected script fixture;
its expanded tests and the final requirement audit remain outstanding.

The paired-72 executable book run exposes a script-state regression in
`11-scripts.md:91`: a masked function increments the shared field, but later
top-level code prints a stale constructor-local zero. Writer discovery scans
only top-level functions before masks are flattened. Source 74 stages recursive
mask-only writer discovery (ordinary nested classes stay separate) and unions
writes for same-named functions instead of replacing their previous summary.
`check-script-book-usage.py` now checks the book tally directly and as a relocated
artifact, plus nested masks, same-named masks and ordinary overloads. The fix is
frozen in `out/facilities-source-74/`. Its compiler probe passes the complete
script-book workflow suite (`out/facilities-script-state74-probe.log`), including
relocated tally artifacts, nested masks and overloads. The standard scripting
runner reaches its embedded harness 120-second deadline under concurrent builds
(`out/facilities-scripting74-probe.log`), so it is not a passing full suite.
A diagnostic-only rerun of the same embedded checks with per-check logging
completes successfully (`out/facilities-embedded74-trace.log`), including the new
shared-state assertion. The trace takes 135 seconds under the concurrent build
load. The scripting runner now has a configurable `--embedded-timeout` (180
seconds by default) for its complete API harness; all assertions remain enabled.
The paired-74 build subsequently completes and is frozen with 211 artifact hashes
in `out/facilities-candidate-74/`. A default-runner recheck remains required.
The ongoing bootstrap 73 uses the older frozen sources and must not be reported
as validating this correction.

A separate native-mask audit reproduces rejection of a generic `ref T` setter
calling a fully handled generic data wrapper
(`out/facilities-native-generic72-audit/compile.log`). Source 75 stages treating
opaque generic results as data at a closed boundary, while concrete callable
results and unknown effect rows retain effect-aware transport. The expanded
native-boundary suite covers generic setters, transported callable values,
source-removed DLL forwarding and C# generic setters. Source 75 freezes both
this change and the source-74 script-state fix; its build is active. The compiler probe passes all 13 native-boundary
source/script cases, source-removed generic DLL consumers and C# generic setters
(`out/facilities-native-effect-boundaries75-probe.log`). This includes transporting
an effectful callable through a generic setter and invoking it under a handler;
unknown callback rows and invalid masks remain rejected. Complete paired
validation is pending. Later worktree tests include these new
regressions, so the ongoing paired-72 runner may report the known old behavior;
its earlier passing suites do not validate either staged correction.

## Broader regression audit after paired 75

Commits through `782d6a6` include the closed native masks, generic masks, script
mask-state correction and configurable embedded deadline. Paired 75 completes
its development build and is frozen in `out/facilities-candidate-75/`. Its
acceptance run uses frozen source-76 tests to avoid changing fixtures mid-run.
The earlier paired-72 run completes 33/35 suites: its two failures reproduce the
newly added masked-state and open-generic regressions against the old compiler.

Full bootstrap 73 builds both compiler stages, all four Nitra stages, portable
runtime, scripting, LSP and VSIX, then exposes these broader failures. They are
not hidden by the passing facility matrix:

| Failing suite | Current evidence and followup |
| --- | --- |
| Book | Only the masked-state tally fails; the paired-74 scripting workflow and embedded/CLI suites pass after its correction. |
| Book variants | Nested async script lambdas select a display object while their implicit script receiver still belongs to the machine. Source 78 stages a common storage owner; not yet validated. |
| File modules | `Sum` fails after an awaited captured loop. Its IL retains ordinary receiver locals across resume; synchronization creates those locals after coroutine hoisting. Staged persistence and assignment sequencing corrections need a fresh compiler and execution checks. |
| Grammar regressions | Generic array interface dispatch throws from CLR `GetInterfaceMap`. The corrected runtime passes both array source/script cases and all five upstream grammar fixtures (`out/facilities-grammar77-probe.log`). |
| Pascal | The front end requests deep snapshots of mutable compiler metadata and saved scope references. Targeted reference migrations pass the front end, grammar, all 31 programs and diagnostic checks (`out/facilities-pascal75-migration.log`). |
| Corners | Generic swap now uses an ordinary mutable temporary; unchecked Content reports its snapshot boundary. All 11 previously affected source/script/parallel/incremental runs pass on paired 75. |
| Continuation | The plugin fixture dereferences nullable reflection output without a check. An explicit `MethodInfo` narrowing and path-safe runtime suffix removal pass the isolated failing stage, including a workspace path with spaces (`out/facilities-continuation75-copies-run-r3.log`); the complete suite rerun is pending. |
| Nitra comparison | 71/72 pass; the definition fixture exceeds its 30-second isolated-worker deadline. A 120-second isolated retry passes native, side and recovery checks (side wall time 41 seconds). The subsequent complete default-deadline rerun passes all 72 correctness cases (`out/facilities-nitra-comparison73-deadline-recheck.json`); the harness still explicitly makes no general Nitra-equivalence claim. The default worker and bootstrap deadlines are 120 seconds. |
| Incremental | The old test requires all but two compiler files to reuse IL. Qualified contracts intentionally request conservative retyping, including constructor dependents. The updated check retains actual IL reuse, exact IL/message equivalence, execution of the spliced compiler, and full declaration-edit invalidation; its complete rerun remains required. |

Source 77 provides the corrected runtime and richer closure-owner diagnostics.
Its direct script reproduction is in `out/facilities-async77-audit/compile.log`;
`out/facilities-async73-sum.il` shows the skipped receiver locals after resumption.
Source 78 freezes the first combined synchronization/capture corrections. A later
worktree adjustment also moves the RHS before loading already-selected assignment
storage, avoiding another invocation-local spill in the IL emitter. That final
adjustment is not in source 78; source 79 freezes it and is building. The focused
source-78 test passes the nested script receiver case in source and scripts,
then reproduces the remaining captured-loop failure with a gated task
(`out/facilities-async78-probe-r2.log`). The gate guarantees suspension without
relying on scheduler timing.
Neither the running bootstrap 76 nor the paired-75 matrix validates these later
corrections. No completion or push is claimed, and tracked bootstrap binaries
remain unchanged.

## Coroutine storage correction (source 82)

Paired 82 completes the development build and is frozen with 211 artifact hashes
and its 533-input manifest in `out/facilities-candidate-82/`. Focused compiler
checks use the same compiler/runtime with source-81 macros (the executable macro
changes are identical to source 82). All seven gated source/script cases pass:
receiver selection, preceding call arguments, tuple values, nested script async
callbacks, captured loops, field assignment selection and array index evaluation
once. The first six pairs are in `out/facilities-async82-probe.log`; the corrected
array fixture passes in `out/facilities-async82-array-r3.log`. The earlier array
fixture incorrectly used `++` as an int-valued expression; Nemerle returns void
there. Ordinary block returns remain rejected inside call arguments in source,
script, parallel and incremental modes (`out/facilities-goto82-negative.log`).

The correction keeps late synchronization operands in the existing coroutine,
leaves the synchronization guard invocation-local, sequences the RHS before
loading already-selected assignment storage, and puts an implicit script receiver
in the same display object as its other captures. Raw async spilling no longer
moves receiver/argument/assignment selections after an await. Aggregate operands
use transparent temporaries; only compiler-marked suspension exits bypass the
ordinary expression-context restriction on block returns. User `def` and
`mutable` binding rules are unchanged.

The complete continuation suite now passes
(`out/facilities-continuation75-migration-full.log`). The incremental unchanged
compiler build reuses 120/143 files with equal normalized IL and diagnostics;
body-edit, spliced-compiler execution and declaration-edit checks remain running.
The complete native source API suite passes all 52 checks after 840 seconds under
concurrent load (`out/facilities-native-source73-diagnostic.log`); its old
300-second aggregate deadline was insufficient. A configurable harness deadline
allows 1200 seconds for its 19 compiler invocations and 2400 for the dialect
harness's 41 invocations; the complete dialect diagnostic run is still active.
No assertions or native-engine checks are disabled.

Full synchronization, book, book-variant and file-module reruns are active on
probe 82. They are not yet passing gates. The old bootstrap 76 predates these
corrections, so a current-source full self-bootstrap and final installer/editor
acceptance are still required. Macro documentation after source 82 changes only
the description of spilling; its next full snapshot must include that text.

## Earlier acceptance history (paired 69)

Paired 69 is frozen in `out/facilities-candidate-69/` with 211 artifact hashes and
its exact 533-file core input manifest. The combined acceptance run completes
**33 of 34 suites successfully** (`out/facilities-acceptance69/results.json`).

| Area | Evidence on paired 69 |
| --- | --- |
| Ownership and resources | Ownership, resource cleanup, field boundaries/access, contract compatibility and dispatch pass, including source/script/DLL/C# paths. |
| Borrowed results | Complete projected-result suite passes: public owned-field origins, aliases, indexed calls, consuming-argument exceptions, ref/out address selection, struct receivers and source-removed DLL consumption. |
| Immutable snapshots | Immutable policies, snapshots and snapshot-incremental suites pass. |
| Higher kinds | Runtime, dynamic access discovery, complete pseudo declarations, kind boundaries and incremental body/profile invalidation, rejection and recovery pass. |
| Synchronization and logical cells | Cell, nonlocal-reference and full synchronization suites pass, including runtime-only DLL/C# boundaries and ref-return evaluation order. |
| Effects | Effects, source-effect DLLs, callables, source/DLL/external resumable dispatch, composition, formulas, late diagnostics, incremental effects, both freshness variants and callable effect types pass. |
| Macro zones and scripting | Both complete suites pass, including embedded scripting checks. |
| Type flow | All cases except exact diagnostic-count checks pass. `result-top-level-unchecked` prints the same primary diagnostic twice in file and script compilation. This is a failing suite, not a passing acceptance result. |

Every suite log and command is retained under `out/facilities-acceptance69/`.
Earlier paired 65's six selected macro/kind/synchronization/nonlocal-cell/effect-type
suites also all pass (`out/facilities-independent65/results.json`).

Editor source migration against paired 69 passes **97 language-server protocol
checks** (`out/facilities-editor69-reference-tests.log`). The packaged VSIX passes
contents and bundled-server initialization checks
(`out/facilities-editor69-extension-tests-recheck.log`). This checks the package
without installing it into an IDE. The first corrected build failed while writing
its default cache outside the sandbox; the approved workspace-cache retry passes
(`out/facilities-editor69-reference-cache-build.log`). The original 17 reference
binding migrations and diagnostics are recorded in
`out/facilities-lsp69-reference-sites.json` and
`out/facilities-editor69-original-diagnostics.log`.

## Bootstrap and current work

Full self-bootstrap 69 passes both compiler stages, macros, CLI and runtime2,
then passes Nitra runtime, DotNetLang and grammar. It fails compiling Nitra's
compiler sources because 19 implementation references request immutable `def`
snapshots (`out/facilities-self-bootstrap-69.log` and its `logs/nitra.log`).
This is a partial bootstrap, not a successful full bootstrap.

Those 19 sites in Nitra `Compiler.n` and `Macros.n` now use explicit references;
tuple reads preserve their referenced components. The audit is
`out/facilities-nitra69-compiler-reference-sites.json`. Their isolated compiler
recheck passes (`out/facilities-nitra70-compiler-reference.log`), reusing the
passed dependency assemblies from the 69 bootstrap. This proves the corrected
compiler stage against those dependencies, not full integrated grammar acceptance.

The duplicate type-flow diagnostic comes from higher-kind call probing typing
an ordinary receiver before ordinary member binding types it again. Source 70
reuses that typed receiver and returns immediately on a receiver error; it does
not suppress diagnostics globally or weaken the tests. Its paired build is
recorded in `out/facilities-integration-build-70.log`. Its compiler builds and
passes the exact remaining diagnostic regression in default, serial and script
modes (`out/facilities-receiver-diagnostics70.log`): one primary error, nonzero
exit, no cascades. Its complete 62-case file/script type-flow rerun passes
(`out/facilities-type-flow70-probe.log`), but does not include the three new
qualified-name compatibility cases below. The portable-runtime failure remains
a separate failed gate.

Source 70 is frozen both as 533 core inputs and as a complete 5,640-file snapshot
(`out/facilities70-input-sources.json`,
`out/facilities70-bootstrap-sources.json`). It includes the editor and Nitra
migrations and the expanded bootstrap gate list: all 14 facility scripts formerly
omitted from normal bootstrap tests are registered, including separate DLL
dispatch and field-initializer variants. The full source-70 bootstrap fails in its compiler/runtime stage
(`out/facilities-self-bootstrap-70.log`), before the expanded tests, without
updating tracked boot binaries. The earlier immutable snapshot 69 does not include these changes.

Source 70 fixes the duplicated diagnostic, but the paired build and full
self-bootstrap fail compiling the portable runtime: replacing a parsed receiver
with a typed node changes qualified `list.Nil` / `list.Cons` lookup when a local
is also named `list`. The bootstrap failure is in its compiler/runtime stage,
not a completed Nitra or test run. Both source-70 builds are terminal failures;
the exact diagnostic checks above remain narrower passing evidence.

Source 71 preserves parsed qualified-name lookup and scopes a saved value
receiver to binding that call's target. Nested probes save and restore the prior
scope. Three new file/script cases cover list constructors and a static member
whose type name also names a value. All three pass on paired 69 as files and
scripts (`out/facilities-qualified-receiver69-baseline.log`) and fail on probe 70
(`out/facilities-qualified-receiver70/`). Source 71 is frozen and building in
`out/facilities-integration-build-71.log` and the complete paired build passes,
including portable runtime and scripting. All three compatibility cases pass as
files/scripts on probe 71 (`out/facilities-qualified-receiver71.log`), and the
single-primary diagnostic passes default/serial/script modes
(`out/facilities-receiver-diagnostics71.log`). Paired 71 is frozen with 211
artifact hashes in `out/facilities-candidate-71/`. Its combined 34-suite run is
active in `out/facilities-acceptance71/`, including the expanded 65-case type-flow
suite; full current-source bootstrap is active in
`out/facilities-self-bootstrap-71.log`. These complete-run results are pending.

The source-71 completion audit finds a distinct native-mask boundary gap:
`Set(value:ref int) { value=Answer(); }` is rejected even when `Answer` has a
checked empty effect contract and closes its handler before returning an int.
Evidence is in `out/facilities-native-boundary71-audit.log` and the permanent
fixture baseline `out/facilities-native-effect-boundaries71-baseline.log`.

Source 72 stages closed data-mask recognition through the existing effect
formula/mask checker. A native-data contract does not propagate a callee's
internal callable-lowering requirement to its caller, and source CPS calls use
the ordinary closed wrapper at that boundary. Open/symbolic effects and callable
factories retain transport. Generic instances use their actual call result type
while reading the defining contract. No native ref/out storage is captured or
copied into a resumable frame. A new suite checks source/scripts, aliases,
generics, named/native masks, DLL-only forwarding, native C# ABI, and rejection
of genuinely escaping effects or invalid masks. It is registered in both the
facilities runner and normal bootstrap gates; the staged correction is not yet
validated.

Full bootstrap 71 passes both compiler stages, all four Nitra stages, portable
runtime, scripting and LSP builds, then stops at extension dependency download
blocked by the sandbox. The approved packaging-only retry uses the same frozen
sources; this remains a partial bootstrap with its normal test phase unrun.
The separately running paired-71 acceptance is still valuable baseline evidence;
it does not include the new source-72 native-boundary suite.

## Outstanding work

The receiver correction and integrated Nitra compiler migration pass on source 71.
Complete one current full self-bootstrap with the expanded gate list,
then finish book variants, editor packaging and installer/regression validation
against its final toolchain. Check the implementation against the complete plan,
not just the passing test list, before declaring completion or pushing.

Private owned-field origins and checked simple getters now pass shared and
exclusive source/DLL checks, including incremental metadata reuse. Indexed-result
paths, mixed origins and escaping holder contracts, and source resumable
construction/ref-out signatures remain outstanding implementation or acceptance
areas. Async/iterator effect integration also needs its completion audit. Native
CLR ref/out calls inside handlers are already a distinct passing path.

## Investigation history

Everything below records earlier implementation checkpoints. Statements that a
build is running, a facility is absent or a test is failing describe that earlier
checkpoint; the current evidence and outstanding work above take precedence.


Everything below records earlier implementation checkpoints. Statements that a
build is running, a facility is absent or a test is failing describe that earlier
checkpoint; the current evidence and outstanding work above take precedence.


The entries below record intermediate states. References to builds being active
describe their state at that checkpoint; the current summary above takes precedence.

The complete paired-51 ownership-contract suite passes, including source/scripts, source-removed libraries, ownership-qualified interfaces and ordinary C# masks (`out/facilities-ownership-acceptance51/ownership-contracts.log`). The runner has advanced to partial moves. Source 55 is now actively building in `out/facilities-integration-build-55.log`; its diagnostic changes remain unvalidated until that build completes.

IL inspection of the native-out baseline confirms that `TryParse` receives a copied temporary and both `Run` bodies are empty (`out/facilities-native-ref-il/baseline.il`). Recompilation prints the late lease diagnostic while returning success (`out/facilities-native-ref-il/repro-compile.log`). Late effect lowering reenters an already-committed method typing state without propagating its new diagnostic counts. Source 55 stages delta propagation to the previous state and stops subsequent lowering/emission stages after an error. The new `check-effect-diagnostics.py` baseline also exposes a secondary ICE when lowering continues after rejecting a resumable local ref/out signature (`out/facilities-effect-diagnostics51-baseline.log`). These fixes and their default/serial/script regression checks are not yet execution-validated; source 54 remains building its earlier address/capture changes.

The new `tests/check-kinds-incremental.py` passes on paired 51 (`out/facilities-kind-incremental51.log`): unchanged incremental rebuilds retain DLL constructor adapters; a changed access body updates an unchanged caller; a changed string-index profile rejects its unchanged incompatible `List[int]` caller; restoring the integer-index profile restores valid execution. Successful outputs are consumed with both producer files removed. This verifies incremental correctness and metadata deployment, not universal IL reuse of generated access schemes. The complete kind-boundary suite also passes on 51 (`out/facilities-kinds-snapshots51/kind-boundaries.log`).

Builds 52 and 53 were explicitly cancelled as superseded (both exit 130), and the cumulative paired-54 build is now active in `out/facilities-integration-build-54.log`. This consolidates closure membership and all six native-address cases into one compiler/runtime image. The complete pseudo suite now passes on paired 51, including recursive constructors, conversions, boxing profiles, source-removed DLL consumption and the ordinary C# wrapper (`out/facilities-kinds-snapshots51/pseudo.log`). Kind-boundary, ownership and other final gates remain in progress.

Source 54 freezes the native-address correction together with eager array bounds and reference-field null checking before later effectful arguments. Six new source/script callable cases cover these paths. Source 53 is building the initial lvalue correction; 54 is prepared for its subsequent build, not execution-validated. An isolated compilation of the full CPS file cannot validate it independently because its existing compiler-internal members are inaccessible from a separate assembly; complete paired builds remain the validation gate.

The complete paired-51 field-access suite passes (`out/facilities-ownership-acceptance51/field-access.log`). Resource validation exposes duplicate closure-field allocation in `closure-cleanup`; source 52 stages idempotent closure capture membership during generated replay and loop merging, with a more specific duplicate-storage diagnostic. Its paired build is active. A new native-out-in-handler regression reproduces invalid IL on 51 (`out/facilities-native-ref51-baseline.log`). Source 53 stages lvalue-preserving native ref/out argument lowering, with source/script cases for out locals, ref locals after resumption, ref locals before a suspending argument, and selected array slots. This does not yet implement resumable ref/out signatures or prove these changes pass. The current-source isolated self-bootstrap is active in `out/facilities-self-bootstrap-51-current.log`; it uses an immutable 5,637-file snapshot and does not update tracked boot binaries. Native Nitra runtime and DotNetLang pass; grammar is building. Higher-kind/snapshot acceptance is active in `out/facilities-kinds-snapshots51.log`, with access discovery passed.

Compiler 51 passes all 15 targeted checks (`out/facilities-indexed-acceptance51/results.json`): nine indexed-loan source/script cases, inherited foreign callback rows and masks, the effect-incremental suite, both constructor-body and field-initializer proof-cache variants (including corruption fallback and DLL-only proof consumption), formula identities/scoped-row parsing, and Nitra runtime. Complete paired 51 is frozen with 211 recursive artifact hashes and 533 exact core-input hashes in `out/facilities-candidate-51/`. Broader ownership/resource compatibility is running in `out/facilities-ownership-acceptance51.log`. Nitra DotNetLang required three additional reference bindings; its runtime passes and the complete native build remains active in `out/facilities-nitra50-complete2.log`. No complete bootstrap/editor acceptance or overall completion is claimed.

Compiler 50 builds completely and passes eight of nine indexed-loan cases in both source and scripts; the remaining disjoint-index failure comes from treating an indexed read as whole-array access. Source 51 stages path-specific read checking while retaining index operand visits. The existing effect-incremental suite passes all replay, invalidation and corrupt-cache checks on compiler 50. The dedicated constructor-body proof suite also passes reuse, child-publication invalidation, corrupt-cache fallback and DLL-only consumption (`out/facilities-freshness-cache50-body.log`). The field-initializer variant exposed missing constructor initializer trees in freshness recording; 51 includes those typed initializers and their dependencies. The scoped-row parser fix now matches known method-scoped names before identifier lexing; an isolated compiled parser round-trips the previously invalid method-signature symbol (`out/effect-parser-preflight/run.log`). Nitra runtime passes after reference-preserving binding updates in six tracked upstream files (`out/facilities-nitra50-reference-recheck2.log`); its complete DotNetLang/grammar/compiler build is active in `out/facilities-nitra50-complete.log`. Full core 51 is still building and these staged core fixes have not yet passed their complete execution suites.

Source 49 reaches compiler body checking but fails at `RewriteLoans`: destructuring a tuple read from the mutable capture list requests immutable snapshots of compiler metadata. Source 50 uses explicit mutable reference locals for that tuple and its two elements. The corresponding isolated compiler-API preflight compiles successfully (`out/indexed-capture-preflight/compile.log`). The complete source-50 build is active (`out/facilities-integration-build-50.log`); indexed-loan and validation-fix execution checks remain pending. This corrects implementation-local reference handling, not source-language `def` or `mutable` semantics.

Current revision 49 is frozen in `out/facilities-source-49/` and building in `out/facilities-integration-build-49.log`. It combines indexed-loan selection/provenance and replacement cleanup with row-aware inherited effect parsing, constructor-proof incremental replay/dependency invalidation, and kind checks deferred until forward generic parameters are bound. Proof-cache fallback also preserves exported constructor markers after source recompilation. The source-48 build was cancelled as obsolete; 49 includes reference-identity corrections and that cache-marker fix. There are no execution claims for these new changes yet. The dedicated freshness baseline now compiles its inputs as a library and reproduces zero reuse on paired 46 (`out/facilities-freshness-cache46-baseline-recheck.log`). Indexed-loan acceptance has nine source/script cases, listed in `out/facilities49-indexed-cases.json`.

The paired-46 compatibility run finishes with formula, callable-type, source-DLL, callable and composition passes, but two failures remain: inherited latent-row parsing in the effects suite and zero IL reuse in effect-incremental (`out/facilities-dispatch-acceptance46/`). The self-bootstrap builds compiler1, compiler2, both macro/CLI stages and runtime2 successfully, then fails in Nitra runtime at a kind-check Iter2 arity mismatch (`out/facilities-self-bootstrap-46/logs/`). These are not completed gates. Source 48 stages row-aware parsing, deferred forward kind checks and constructor-proof cache replay, alongside the indexed-loan implementation. Source 47 fails compilation at two accidental immutable-copy declarations; mutable reference declarations are staged in 48. Nine indexed-loan cases are added to `tests/check-field-access.py`; the scalar baseline fails as expected on 46. `tests/check-freshness-incremental.py` covers proof reuse, changed child publication, corrupt-cache fallback and DLL-only proof consumption. The source-48 build remains active; subsequent conservative proof-cache fixes in the worktree require the next immutable build revision. No commit or push has occurred.

Paired candidate 46 passes all three complete resumable-dispatch suites: source/script, DLL producer source removed, and separately compiled implementations (`out/facilities-dispatch-acceptance46/`). Each includes all nine positive cases and the six source/script rejection checks. The wider effect/formula/incremental/callable compatibility run remains active (session 79355). The complete paired-39 regression run passes all 13 selected suites, including macro zones and embedded/CLI scripting (`out/facilities-callable-acceptance39/results.json`). All 14 effects-chapter examples pass with compiler 46 (`out/facilities-book-effects46.log`), including the new interface example. Source/runtime inputs are exactly frozen 46. A complete 5,636-file bootstrap snapshot and manifest (`out/facilities46-bootstrap-sources.json`) now drive an isolated self-bootstrap (`out/facilities-self-bootstrap-46.log`, session 12636); no tracked boot files are replaced. Indexed and escaping field loans, remaining kind/snapshot coverage and final editor/bootstrap gates remain open.

Source 46 is now building against paired 42 (`out/facilities-integration-build-46.log`). The obsolete source-45 build was cancelled (exit 130). The rejection baseline passes all six source/script cases for missing interface members, missing abstract overrides and an unauthenticated user-written generated-slot prefix (`out/facilities-resumable-dispatch42-negative-baseline.log`). Those checks are part of the default dispatch acceptance and available alone with `--negative-only`; they must also pass on the new compiler. The paired-39 synchronization suite has passed, including runtime-only C# masks and ref ABI deployment, and macro-zone checks are running.

Compiler 44 now passes interface, abstract and multilevel base-call dispatch in source/scripts (`out/facilities-resumable-dispatch44-targeted.log`). Its pure override fails because inherited allowances are accidentally checked as explicit exact formulas; source 45 checks exact equality only for an explicit source annotation and exports inherited allowances separately. The pure-base positive test was invalid under the existing exact-formula rule and was removed; exact annotation semantics are preserved. External implementations still fail before lowering because imported generated slots are checked too early (`out/facilities-resumable-dispatch44-external.log`). Frozen source 46 defers only authenticated computation slots with a matching actual source implementation and checks the obligation after lowering; it has not been built yet. Compiler 45 remains building. The paired-39 regression run now passes ownership contracts, nonlocal cells, kind boundaries and higher-kind DLLs in addition to the previous callable/effect/runtime/field passes; synchronization is running.

The compiler-42 DLL probe passes virtual, abstract and constructed generic-base dispatch as source and scripts with producer source removed (`out/facilities-resumable-dispatch42-dll-targeted.log`, exit 0). These use compiler 42 on paired-39 support and do not replace final paired validation.

Candidate 42 passes abstract dispatch and pure abstract implementations in source/scripts (`out/facilities-resumable-dispatch42-targeted.log`), but its generated interface declarations fail the interface modifier check. Candidate 44 corrects those implicit modifiers and discovers bodyless contracts directly from declared members, including contract-only libraries. It includes source 43's inherited-bound and pure-base slot fixes. Candidate 43's obsolete build was cancelled before completion; candidate 44 is building from `out/facilities-source-44/`. The dispatch tests now also separate contract DLLs from consumer implementations (`--dll --external-implementation`), and all three transports are registered in the validation runner.

The compiler-41 probe passes virtual dispatch, generic virtual methods, constructed generic base classes and pure overrides in both source and scripts (`out/facilities-resumable-dispatch41-targeted.log`). This probe uses compiler 41 with paired-39 support; it is targeted evidence, not final paired acceptance. Candidate 42 adds abstract/interface computation declarations and mappings and is still building. Frozen source 43 additionally preserves inherited effect bounds on unannotated overrides and emits computation slots for declared effect bounds even when a base body is pure; source 43 has not been built yet.

Candidate 42 stages resumable virtual, abstract and interface dispatch. Computation entries inherit class override names and virtual slots; bodyless contracts get abstract computation declarations; interface implementations map their computation entries to the corresponding interface slots. Pure implementations also need those slots. Source inputs are frozen in `out/facilities-source-42/`; the paired build is running in `out/facilities-integration-build-42.log`. These changes are not yet execution-validated. `tests/check-resumable-dispatch.py` covers ordinary and pure overrides, multilevel base calls, generic methods/owners, and optional DLL consumers with producer source removed.

Candidate 39's cumulative regression run has passed source-callables, effects, source-effects-dll, composition, runtime and field-access. Ownership contracts and subsequent gates remain in progress in `out/facilities-callable-acceptance39.log`. The passing callable cases include returned generic closures and distinct instance receivers; the book now distinguishes those results from the unresolved dispatch boundary.

This is an engineering progress record, not a statement that the complete language extension is available.





The candidate 29 effectful-lambda probe executes as source but fails as a script because the old call-graph scan attributes a nested lambda's operation to the script constructor (`out/facilities-effectful-callables29-targeted.log`). Candidate 32 retains candidate 31's scoped summaries and adds native construction-time lowering of local-function regions, plus reconstruction of outer storage capture membership during generated replay. This keeps base construction native while lowering the local computations after it. The new paired build uses `out/facilities-source-32/`; execution validation is pending. Candidate 28's complete callable qualification suite passes in `out/facilities-callable-compatibility28/effect-types.log`, alongside the previously recorded DLL/composition passes; its general effects suite remains failed at the known quotation regression.



Candidate 32's compiler probe executes effectful function values with zero, one and two arguments and with void results in both source and scripts (`out/facilities-effectful-callables32-targeted.log`). Its paired build is finishing. Candidate 31's generic callable DLL test reaches `GetCustomAttributesData` on a Reflection.Emit instantiation proxy and throws (`out/facilities-callable-dll31-targeted.log`). Candidate 34 normalizes method/type attribute lookup to the underlying generic declaration and retains conservative unknown safety when a proxy cannot supply metadata. It includes candidate 33's tail-marker normalization; input sources are frozen in `out/facilities-source-34/`. The full callable/DLL/C# acceptance and final gates remain pending.








The next dispatch boundary has concrete failing acceptance cases in `tests/check-resumable-dispatch.py`, recorded against paired candidate 39 in `out/facilities-resumable-dispatch39-baseline-recheck.log`. Calls through a virtual base slot return 2 instead of the derived implementation's 42; abstract/interface calls execute an ordinary wrapper and lose the caller's handler, producing an unhandled Ask operation. Each case reproduces in source and scripts. These are runtime suspension/dispatch failures, separate from the passing existing pure/override effect-contract checks. The baseline tests are staged independently of the currently passing callable suite; dispatch implementation remains unfinished.

Candidate 39 completes the paired build and is frozen with artifact/source manifests in `out/facilities-candidate-39/`. Its complete callable suite passes on that image (`out/facilities-callable-acceptance39/source-callables.log`): ordinary/captured/native-recursive functions, saved multishot and caller-handler/helper forwarding, callable field routing/evaluation order, effectful arities/void results, returned/instance/generic closures, DLL-only consumers, scripts and positive/negative C# mask checks. Wider effects, ownership, field, cell, kind, synchronization, zone and scripting gates continue in `out/facilities-callable-acceptance39/`. The earlier duplicate probe regression run is cancelled in favor of these paired-image checks. This proves the listed callable cases, not the remaining whole-plan boundaries.

Candidate 39's compiler stage passes. Its targeted callable-field, field-evaluation-order and generic DLL checks pass in source/scripts (`out/facilities-field-dll39-targeted.log`). The generic producer source is removed before consumption; a C# caller executes the ordinary closed handler wrapper, and an unmasked effectful callable factory is rejected by C#. The full callable suite and effects/DLL/composition/runtime regressions are now running against an isolated candidate-39 compiler probe with paired-37 support. The full paired candidate-39 build remains running; final-image acceptance is not yet claimed.

Candidate 38's compiler stage passes. Targeted source/script execution now passes returned effectful lambdas, instance effect methods and returned closures from two distinct receiver objects (`out/facilities-returned-instance38-targeted.log`). This verifies both transport marking and receiver rebinding at those boundaries. Candidate 39 continues building the cumulative callable-field correction; its source snapshot remains unchanged. The full generic DLL/C# and combined callable acceptance have not yet passed.

Candidate 37's compiler stage passes. Its generic closure library and DLL consumer both compile, clearing the invalid base-type metadata. Execution then exposes a callable held in a module static field being routed as an ordinary static method (`out/facilities-callable-dll37-targeted.log`). The focused module-field case reproduces the same unhandled-effect path (`out/facilities-callable-field37-baseline.log`). Candidate 39 distinguishes static method references from static callable-field values in demand discovery, scope summaries and CPS invocation; the latter now enter value evaluation and effect-aware dispatch. Its source is frozen in `out/facilities-source-39/`. Candidate 38's returned-closure and instance-receiver corrections and candidate 39's cumulative field correction remain under build/validation. A two-instance returned-closure case checks independent receiver identity. The full goal and final gates remain incomplete.

Candidate 35 completes the paired build. Its full callable run passes native recursion in source/scripts, confirming the self-tail reference correction, along with arithmetic/captured-local lambdas, saved resumptions and effectful arities. It stops at returned non-generic closures (`out/facilities-source-callables35-full.log`). Emitted IL shows generated `apply`/`InvokeEffect` wrappers lowered again on a later solver queue; candidate 38 marks computation transport methods explicitly. A separate instance-method probe prints 2 instead of 42 (`out/facilities-instance-effect35-baseline.log`), exposing an old captured-this reference in the new helper. Candidate 38 rebinds that reference through T2's new root receiver. Candidate 36's generic mapping change initially writes a read-only compiler bookkeeping field; candidate 37 makes that field mutable. Candidate 37 and the cumulative candidate 38 are under build, with immutable inputs in their `out/facilities-source-*` directories. No callable checkpoint or push is claimed.

Candidate 33 passes ordinary arithmetic lambdas and lambdas capturing a lowered local in both source and scripts (`out/facilities-native-callables33-targeted.log`, first four checks). The native-recursion acceptance case exposes an old function declaration retained inside a self-tail node. A diagnostic-only compiler copy selects the existing detailed assertion and identifies `Loop` as the missing binding (`out/facilities-native-recursion33-diagnostic-recheck.log`); this instrumented image is not an acceptance toolchain. Candidate 35 explicitly rewrites a self-tail node's function reference as well as its arguments. Candidate 34 completes the paired build and advances the generic DLL case past reflection-proxy contract lookup, then fails metadata repair. A diagnostic-only platform copy retains the raw image: the generic closure base signature ends in `1E00` (method variable) instead of a class variable. Candidate 36 starts closure copying from the retained source method's parameter names before composing the helper substitution. Its source snapshot is `out/facilities-source-36/`; both latest builds are pending validation. No tracked bootstrap binaries are changed.

Candidate 32 also passes effectful function values with zero, one or two arguments and void results in source/scripts (`out/facilities-effectful-callables32-targeted.log`). The complete candidate-28 callable qualification suite passes (`out/facilities-callable-compatibility28/effect-types.log`); the effects suite's earlier loop failure is separately corrected and checked on candidate 29. Final-image regressions remain required.

Candidate 31 completes the paired build, but the pure arithmetic-lambda probe still reaches T2's premarked-call assertion (`out/facilities-native-callables31-targeted.log`). Candidate 33 accepts retained call/self-tail forms and derives their tail position again from the new walk context. Candidate 32 also includes complete local-function subtree lowering inside native constructor boundaries and rebuilds root capture membership after that lowering. These inputs are frozen in `out/facilities-source-32/` and `out/facilities-source-33/`; both builds remain under validation. All 13 examples in the updated effects chapter, including saving a resumption, pass on candidate 29 (`out/facilities-book-effects29-escaped.log`). The book's status chapter now records the verified module initialization, field-contract and higher-kind results instead of their old pending states.

Candidate 29 completes the paired build. Escaped multishot resumptions, invocation under the caller's outer handler and forwarding through a named source helper now execute correctly in both source and scripts (`out/facilities-escaped-callables29-targeted.log`). The handler-loop case also passes in both modes, including that suite's DLL/mask metadata checks (`out/facilities-handler-loop29-targeted.log`). A pure arithmetic lambda still exposes stale T2 tail-call markers when replaying its already lowered body. Candidate 31 includes normalization of those markers alongside candidate 30's wrapper/call-graph corrections; candidate 30 is cancelled in favor of that complete input snapshot (`out/facilities-source-31/`). The combined callable/DLL/C# acceptance remains unfinished.

Candidate 28 completes a paired build. It retains passing deep source-effect DLL and snapshot/higher-kind composition checks, but the new callable suite exposes stage-two duplicate parameter registration. The effects suite reaches `source-handler-loop` and finds an unspliced argument-count name in generated callable code. A generic returned-closure DLL also exposes stale closure flags on the ordinary wrapper's parameters. Candidate 29 stages explicit registration replay and quotation separation; candidate 30 additionally clears wrapper-only capture flags and separates local-function summaries from creation of function values. The latter keeps factory construction effects distinct from invocation effects, retains effect-aware entries for callable helpers, and marks effectful callable exports as requiring a CLR mask. Candidate 29 completes the paired build and the targeted handler-loop case in source/scripts, plus that suite's separate-library contract checks (`out/facilities-handler-loop29-targeted.log`). Its pure-lambda case now reaches a stage-two assertion on an already marked tail call. Candidate 31 includes normalization of replayed tail calls alongside the scope-summary and wrapper fixes; its immutable inputs are in `out/facilities-source-31/`. Candidate 30 was cancelled because it retains that known replay defect. The expanded source/script/DLL/C# checks remain under validation; these compiler changes are not included in the checkpoint commit.

Checkpoint `4285c09` records the verified field, kind and script-reference changes. Candidate 21 completes the paired build, and the formerly crashing async-local script probe prints 42. The effects chapter's 12 examples and macros chapter's 14 examples pass on candidate 21 (`out/facilities-book-effects21.log`, `out/facilities-book-macros21.log`). The embedded scripting checks exceed their default 120-second wall-time allowance under concurrent builds; a fresh-root diagnostic run completes all embedded assertions with a 600-second allowance. CLI/parity checks pass, including all eleven async/binding programs (`out/facilities-scripting21-cli-acceptance.log`). After reducing concurrent build load, the embedded part also passes with its unchanged 120-second allowance (`out/facilities-scripting21-embedded-recheck.log`). Both parts of the default scripting gate are therefore covered on candidate 21; the final-image gate remains pending.

The source-callable revision remains uncommitted. Runtime checks pass source and packaged variants for escaped multishot resumptions, caller-handler lookup, native fallback laziness, void callable forms and leases covering owned computation execution (`out/facilities-runtime26-acceptance.log`); the complete runtime suite passes. Candidate 28 builds from the immutable source copy `out/facilities-source-28/`, including the dual-entry closure emission and callable-helper propagation. Candidate 25 also exposed an internal bookkeeping binding mistakenly requesting an immutable snapshot of a mutable compiler declaration; retaining that declaration reference in a mutable local is staged in candidate 28. Earlier build errors in quotation token separation, explicit generic construction and a missing ownership namespace import are corrected in that source. Compiler execution tests and the full final gates remain pending; no push or complete-plan claim is made.

Candidate 20 completes the paired build and the full pseudo/higher-kind suite (`out/facilities-pseudo20-full.log`), including recursive constructor growth, covariant native access, conversion/boxing profiles, DLL-only consumers and C# masks. Candidate 19 passes the full nonlocal-reference, field-access, ownership-contract, access-discovery, higher-kind DLL, kind-boundary and composition suites (`out/facilities-integration-acceptance19.log`). Its scripting suite reaches the async-local `plain.ns` parity fixture and crashes while walking a missing typed body. Candidate 21 stages conservative handling of missing constructor-freshness evidence; the compiler stage is built and the isolated `plain.ns` probe now prints 42 (`out/facilities-async-script21/probe.log`). The full paired build and scripting suite remain pending.

Source-callable acceptance now explicitly requires pure function values inside handler methods, escaped multishot resumptions and invocation under the caller's enclosing handlers (`tests/check-source-callables.py`). Candidate 18 rejects these and also emits an internal compiler error after the diagnostic (`out/facilities-source-callables-baseline18.log`). The next revision retains native local functions when no resumable entry is needed and adds a runtime callable computation entry for escaped resumptions. Candidate 23 additionally emits ordinary and computation entries on the same source closure object, retaining capture-cell identity, and forwards callable computations through named source helpers. Its build uses an immutable source copy in `out/facilities-source-23/`. Tests include zero/two-argument and void-result function values. These changes are under build; execution validation and general callable boundary work remain pending.

Candidate 18 completes the paired build and passes module initializer ordering in source/scripts (`out/facilities-initializer18-targeted.log`) plus the complete field-access suite. Its pseudo suite exposes a constraint-reset assertion in adapter variance normalization; its nonlocal suite exposes script state-read macros rejected as ref operands. Candidate 19 clears variance directly on fresh parameter copies without resetting bounds, and resolves compiler state-read operands to their original lexical/field cells while preserving shadowing. A source/script shadowing case is added. These corrections are under build (`out/facilities-integration-build-19.log`); inputs are captured in `out/facilities19-input-sources.json`. Candidate 18's wider ownership/scripting acceptance remains running; no completion claim or push is made.

Candidate 17 completes the paired build and executes abstract-growing recursion in source/scripts (`out/facilities-principal17-targeted.log`). The owned-array factory regression passes in source/scripts, with DLL and C# mask checks also passing (`out/facilities-factory17-targeted.log`). Covariant native interfaces expose variance copied into generated class parameters; explicit Object result contexts also need the weak-hint fallback. Separately, the top-level initializer-order regression is now tested at actual module scope: candidate 17 prints False and dereferences null (`out/facilities-module-initializer-baseline17.log`). Candidate 18 stages all three corrections: neutral adapter parameter variance, last-pass explicit result hints, and statement-order initialization for plain annotated mutable bindings. Its original inputs are captured in `out/facilities18-input-sources.json`; the build is running and these corrections remain unvalidated.

Candidate 16 completes the paired build. Generic demand normalization terminates abstract-growing recursion, but its executed regression exposes missing reusable native profiles (`out/facilities-kind-abstract16-targeted.log`). Access discovery, DLL access, exact kind boundaries and composition pass in `out/facilities-kinds-acceptance16/`. Candidate 17 stages principal native field/property/indexer/method profiles for unambiguous exact signatures, retaining concrete call-site validation and the existing path for overloads/conversions. Candidate 15 also passes the full synchronization suite. Its ownership-contract run stops at `owned-result-array`: ordinary static factories were admitted as constructor freshness candidates; an explicit constructor-kind check is staged for candidate 17. These fixes are under build, not yet claimed validated. Ordinary shared field referents retain synchronization even under an exclusive receiver; the source/script guard probe passes (`out/facilities-exclusive15-shared-referent-recheck.log`).

Candidate 15 completes the paired runtime/compiler/macros/CLI/scripting build and the full field-access suite (`out/facilities-integration-acceptance15/field-access.log`). Scoped exclusive mutation, nested field-slot writeback, replacement disposal, branch-complete constructor proofs and DLL-only positive/negative consumers pass. All twelve Types chapter examples pass (`out/facilities-book-fields15-recheck.log`). The wider run executes native-growing higher-kind recursion in source and scripts, then fails the abstract-growing case at the cycle guard (`out/facilities-integration-acceptance15/higher-kind-access.log`); kind/synchronization/ownership checks continue independently. The next source revision adds abstract-demand normalization and remains under build/validation. Indexed exclusive paths and escaping/nonlocal borrower contracts are still unfinished.

Candidate 15 compiler stage passes with the macro-lvalue correction, branch-complete freshness proof sets and native-demand discharge. Macros/CLI/scripting and integration checks remain in progress. Its original compiler inputs are captured in `out/facilities15-input-sources.json`; subsequent generic-demand matcher work is deliberately excluded from that candidate's source manifest. The new matcher passes isolated compilation (`out/facilities-kind-normalization-preflight2.log`) and is wired into the next source revision, but runtime/integration validation is still pending. Both native-growing and abstract-growing recursive constructor applications have explicit regression cases; the latter reproduces the cycle-guard failure in `out/facilities-recursive-abstract/baseline.log`.

Recursive higher-kind acceptance now has a concrete failing case: `constructor-recursive-growing` in `tests/check-pseudo-declarations.py`, recorded in `out/facilities-kind-recursive-baseline13.log`. Same-type recursion, changing the constructor without growing its argument, and ordinary generic growth compile in isolated controls. Growing `F[T]` through a recursive native container reaches the deep-fixation cycle guard. The access-demand closure currently forwards native receiver demands as well as unresolved constructor demands; that propagation needs normalization before this boundary can be called complete.

Exclusive field-path baseline: `out/facilities-exclusive-field-baseline13.log`
reproduces rejection of a scoped exclusive borrow of an owned field. New
`check-field-access.py` cases specify mutation, overlapping owner access and a
constructor that publishes its holder. This feature needs both a checked
uniqueness provenance and field-slot alias/write-back support. Root freshness
currently recognizes scalars and fresh arrays; a general CLR constructor may
publish aliases, so naming an owned rule is not sufficient evidence. A field
borrow must also preserve the original storage slot when rebound, rather than
only copying its reference into a local. These are implementation requirements,
not completed behavior. Constructor-summary collection, dependency solving,
authenticated DLL metadata and stable field-slot alias/write-back are now
staged in source. Candidate 14 completes the paired build (`out/facilities-exclusive-build-14-retry.log`) and is frozen with source/artifact hashes. Its exclusive field element mutation passes in source and scripts. Slot rebinding exposes an invalid macro-wrapped assignment target during synchronization lowering (`out/facilities-exclusive14-targeted.log`). Candidate 15 stages the lvalue fix and recursive demand normalization. Freshness flow facts now retain the set of possible constructor proofs, so a merge validates every branch instead of discarding otherwise safe alternatives. New cases cover nested replacement, cleanup, DLL-only consumers and safe/unsafe constructor joins; these candidate-15 behaviors remain unvalidated.

Field access checkpoint: candidate 13 completes the paired build in
`out/facilities-fields-build-13.log`, with artifacts frozen in
`out/facilities-candidate-13/`. Its full field-access and field-boundary suites
pass (`out/facilities-fields-acceptance13/`). Checked paths include source and
scripts, immutable constructor initialization after T2's captured-this rewrite,
shared/immutable write and ref/out rejection, unsafe alias escapes, scoped
shared loans of owned fields and tuple components, scope-end release, disjoint
sibling moves/replacements, and field contracts imported from DLLs with source
removed. Loan paths are retained in flow snapshots; whole-owner and overlapping
accesses remain blocked. Candidate 11's full ownership-contract suite passed
before the path change; its candidate 13 rerun and policy-field suite have also
passed (`out/facilities-fields-acceptance13.log`). Exclusive path loans and shared/exclusive slot origins across escaping
holders remain unfinished, as do the source-handler escape boundaries and final
bootstrap/editor acceptance. The Types chapter's eleven examples also pass on
candidate 12 (`out/facilities-book-fields12.log`).

Latest verified kind checkpoint: candidate 10's artifacts and application-marker
source hash match its manifests, and `out/facilities-kind-boundaries-10.log`
passes all source/script/DLL cases, including unused wrong-arity rejection.
`out/facilities-self-build-10.log` completes compiler/macros/CLI/runtime/scripting
using candidate 09 as the compiling toolchain. The isolated scripting run
`out/facilities-scripting-09-isolated.log` passes embedded APIs, CLI/artifact and
runtime-only execution, REPL checks and all eleven async/file parity programs.
New shared/immutable field-access work is unbuilt: baseline candidate 09 permits
a shared-field array write (`out/facilities-field-access-baseline09.log`). Source
checks now cover direct/element writes, unsafe aliases, methods and ref/out,
with declaring-constructor initialization handled separately. The helper passes
an isolated compile; the paired build is in
`out/facilities-fields-build-11.log`. Field borrow lifetimes remain unfinished.
The entries below are earlier checkpoint records.

Latest candidate: `out/facilities-candidate-09/toolchain`, frozen from the
successful paired build in `out/facilities-boundaries-build-r9.log`. Artifact
hashes are in `out/facilities-candidate-09/artifacts.json`. Its field-boundary and
incremental/imported-base snapshot suites pass
(`out/facilities-boundary-acceptance-09/results.json`), as do generic owned-array
returns containing disposable resources in source/scripts
(`out/facilities-dispatch-generic-09.log`). The kind suite passes native value
boundaries, exact arity lookup, explicit applications and DLL access, but fails
the unused imported binary-in-unary-slot rejection. Reflection confirms the
signature is emitted; `type_class` reconstruction drops
`IsConstructorApplication`, so the result kind remains unconstrained. Preserving
that marker and a corresponding source rejection case are staged. Candidate 09
successfully rebuilt compiler/macros/CLI/runtime/scripting in
`out/facilities-self-build-09.log`; that run began before the marker fix and does
not validate it. The subsequent build in `out/facilities-self-build-10.log`
includes the correction. Candidate 08's wider resumed matrix has passed effects,
formulas, incremental effects, callable qualifications and macro zones, as well
as ownership, snapshots, cells and synchronization. Its scripting harness timed
out after 120 seconds; an isolated candidate 09 rerun is in progress in
`out/facilities-scripting-09-isolated.log`.

The book now has a dedicated `15-effects.md` guide, linked from Functions and
the table of contents: inference, exact method contracts, callable bounds,
formula masks, operations, deep/multishot/aborting handlers and CLR wrappers.
All 12 examples pass (`out/facilities-book-effects-09.log`); its eight plain
examples also pass all 24 script/parallel/incremental runs
(`out/facilities-book-effects-variants-09.log`). The macro chapter now compares
ordinary macros, zones and grammars, distinguishes AST power from parser entry,
and demonstrates an AST region wrapper without a Nitra grammar. All 14 macro
chapter examples pass (`out/facilities-book-macros-09-r2.log`). The default book
was rendered into `doc/book/book`, and its navigation and new chapter links were
checked. This is documentation validation on candidate 09, not final acceptance
of the complete language-facilities plan.
The entries below retain earlier development history.

Boundary follow-up to checkpoint `af08268`: the generic kind-check helper's
unqualified `StaticTypeVar` name is corrected. Rebuild r4 completed the compiler,
macros, CLI and portable runtime, then failed initializing scripting: imported
kind inspection ran before CoreEnv was initialized. Rebuild r5 includes its guard.
Candidate 08 passes the complete ownership dispatch suite after correcting its
generic owned-array fixtures to consume ownership-qualified arguments. A new
negative fixture preserves rejection of unqualified generic aliases. Evidence:
`out/facilities-dispatch-transfer-full.log` and
`out/facilities-dispatch-generic-transfer.log`. The book checkpoint renders via
the offline Python builder in `out/book-facilities-boundary-checkpoint/`.
Versioned exact higher-kind signatures and DLL arity tests are staged after r4;
their source changes require a subsequent build and are not accepted yet.
The resource-valued generic-return test exposed owned-array element cleanup
being omitted. Compiler cleanup selection and runtime array traversal are
staged for r5. Recompiled runtime-source contracts pass cycle/alias handling and
cleanup of all 20,000 children despite a throwing child (artifact:
`out/ownership-array-probe/program.dll`); packaged/compiler/script acceptance is
pending. Cleanup uses reference identity tracking and iterative sibling cleanup.
All eight runtime source/packaged gates now pass in
`out/facilities-array-runtime-validation.log`, using candidate 08's compiler and
the rebuilt runtime. This does not validate the newly staged compiler lowering.
Rebuild r6's remaining compiler error was a nullable `DeclaringType` access in
the kind-signature reader; it now uses the already-checked declaring member.
Rebuild r7 (`out/facilities-boundaries-build-r7.log`) includes that fix and the
imported-base snapshot discovery below. Its acceptance is pending. The chapter
14 handler example now checks output 5 and passes ordinary, script, parallel and
incremental execution under candidate 08 (`out/facilities-book14-check.log`,
`out/facilities-book14-variants.log`).
The added imported-base snapshot probe reproduces a missing companion in a
consumer with no local copy expression
(`out/facilities-snapshot-imported-base-probe.log`). Discovery now also follows
authentic imported base companions; that source change is staged after r6 and
still needs rebuilt execution validation.

Follow-up validation: candidate 08's composition, source-effect DLL/C# and
cached-factory snapshot suites pass (`out/facilities-integration-08/`). Handler
lowering now drains generated-type compilation and pending method plans before
CLR finalization, rather than special-casing lambda constructors. Snapshot and
higher-kind helper combinations pass in both source and scripts. The requesting
snapshot file is conservatively retyped until demands are persisted in the
incremental cache. Candidate 07's qualified-library suite, including C# and
incremental checks, verifies the callable-row import correction. General
ownership contracts, all 96 resource checks, full snapshots and synchronization
passed earlier paired candidates; candidate 08's wider matrix remains running.
Final self-bootstrap, editor/book example acceptance and the remaining source
handler/kind/field boundaries listed in the book are not claimed complete.

Current checkpoint: the book's
[`14-language-facilities.md`](book/src/14-language-facilities.md) distinguishes
intended semantics, completed validation and outstanding work. Candidate 02's
full synchronization and ownership-contract suites have now passed. The latest
paired compiler/runtime/macros/CLI/scripting build completed in
`out/facilities-combined-build-04.log`, including handler array/registration,
owned-result and captured-receiver proof fixes. Their execution validation is
pending. The older entries below are a development history, not the current
availability specification. This checkpoint is committed before continuing
validation; it does not replace tracked bootstrap binaries.

Earlier validated effect checkpoint: `/tmp/nemerle-effect-import-cache-contracts/toolchain` builds runtime,
compiler, macros, CLI, portable runtime and scripting. It passes 57 qualified DLL/incremental checks,
28 generic DLL checks, 13 malformed-metadata checks, eight ordinary incremental checks and both
default qualification gates. The preceding identity toolchain passes the full 182 source/script
suite; the final cache-only protection was validated separately. Ownership implementation is
unchanged in this checkpoint: 54 cleanup and 67 immutable-policy checks were rerun successfully
against the earlier reference-contract toolchain. Partial moves, affine escaping closures and
policy-bearing fields remain unfinished, as do source handlers/CPS and real constructor kinds.
The history below records intermediate results; the remaining-work list retains
the full scope. The combined candidate 01 now passes the complete callable-effect
checker suite under its development switch, including DLL/C# and incremental
checks (`out/facilities-integration-01/effect-types-development.log`). Removing
that switch and enabling the same checker by default is staged for the next
compiler build; default-mode acceptance has not yet run. Source handlers remain
under implementation and are a separate acceptance requirement.

Current staged ownership changes are unbuilt: per-binding runtime remainder state
is connected to partial moves into owned locals, consuming calls, owned returns
and owned aggregates. Cleanup follows tuple components and explicitly owned fields;
field replacement restores ownership and cleans up the old live value. Transfer
commits occur after successful evaluation or acknowledged callee entry. Source and
script fixtures and runtime contract cases are staged for the combined integration
pass. Affine closure staging now includes independent capture cells, ownership
transfer checks, generated disposable function objects, per-invocation liveness
guards, and capture cleanup. Source/script fixtures cover ordinary repeated use,
source rebinding, consuming captures and partial capture moves. Delegate wrappers,
including ref/out delegates, now share the generated capture emitter and await
the same integration pass. Async/iterator capture lifetimes and the full callable-contract integration still
need completion and validation, as does nonlocal field borrowing.
The next integration build follows implementation of the remaining main paths,
rather than another expansion of snapshot cases.

Source effect staging now distinguishes operation declarations such as
`effect Ask { def ask():int; }` from named effect-formula masks. Operation signatures
and authentic CLR metadata are connected to nominal effect inference, and the
`perform Ask.ask()` prefix marks the resolved typed invocation for CPS lowering.
The unbuilt CPS stage now lowers sequencing, lexical bindings, assignment,
branches, method calls, operation requests and basic label/return continuations.
Stage-three emission is deferred while the complete source call graph is collected;
resumable methods receive computation entries before their mutually recursive
bodies are lowered. Ordinary CLR signatures retain checked runner wrappers, and
entry-link metadata connects library calls to their computations. Reused source
IL currently falls back to compilation when this stage is enabled. Live affine
bindings are recorded for multishot rejection. Handler clauses, complete loop and
exception-region control flow, virtual/interface dispatch, async boundaries and
CLR masks still require completion and validation before source effects are usable.

Handler staging now accepts `handle { body } with { Effect.operation(args, resume)
=> clause }`, checks ordinary argument/result types and requires exhaustive clauses
for each handled effect. Typed handler IR is connected to inference, ownership
walking and CPS. Clause effects run under enclosing handlers, and resumptions use
the runtime's deep continuation object. Persisted operation identities distinguish
overloads across library boundaries. Computation footprints distinguish closed
handlers that can expose ordinary CLR masks from effects that still escape to an
enclosing computation. Source/script cases and the runtime clause-table contract
are staged; none of these new source handler paths has been built or validated yet.

The staged control-flow pass now includes typed catches, filters, fault clauses
and rethrows. Explicit runtime control scopes let jumps unwind handler/catcher
frames and finalizers before entering their target. Finally frames run on normal
completion, exceptions and jumps; abandoned effect branches run their remaining
finalizers, while resumed branches carry independent activations. Runtime and
source/script cases for these paths are staged for the combined integration pass.
Compiler-generated block return values are passed to their target continuation
instead of using a shared mutable result slot. This keeps branch control state
separate when the same continuation is resumed more than once; explicit user
mutable cells retain their shared-cell semantics.

Local-function computation headers are now staged before their bodies, including
mutual references; recursive tail calls return delayed steps. This connects the
ordinary loop macros to CPS. Pattern-match bodies and guards are also staged;
failure paths share their remaining-case entry instead of duplicating the case
tree. Source/script loop, break/finally and match cases await integration.

Constructor-kind groundwork now has value, variable and arrow kinds, an occurs
check, transactional unification snapshots, and fresh shared-shape copying for
generic parameter lists. Static type parameters retain this separate kind slot.
This is not yet `F<T>` support: type applications, constructor witnesses, generated
access adapters and their metadata still need to be connected to this solver.

The `/tmp/nemerle-immutable-generic-receivers/toolchain` checkpoint adds a generic
`where T : Frozen` clause, where `Frozen` is an
`immutable` rule, now creates a structural immutability obligation instead of a CLR
subtype constraint. The compiler retains native `T`, checks concrete and forwarded
arguments, copies the proof through inherited generic parameters, and persists it
in bounded, validated member/type metadata. CLR callers need ordinary masks for
these constrained APIs. Focused file/script cases pass for inference, forwarding,
argument rejection, class constraints, overrides and pseudo declarations; source
DLL and C# checks also pass, including malformed metadata. All 123 expanded
immutable-policy checks pass, including script DLL consumers, alongside eight
ordinary incremental checks and 40 executable common-concepts book examples.
Cleanup passed all 54 resource checks on the preceding immutable-generics build.
Reference storage and generic reference-type bounds are distinguished: direct
generic struct mutators are rejected, while explicit boxing mutates its copy.
An integration probe still rejected `def saved:T=cell` for a mutable generic cell
despite the new proof. A direct native-value snapshot path is now rebuilding in
`nemerle-immutable-generic-values`; it preserves readonly binding checks and
non-addressable result storage. Generic array/aggregate snapshot shapes remain
separate unfinished work; this change does not claim to complete them.

The native-value checkpoint now builds compiler/macros/CLI/scripting and passes
40 focused immutable-policy checks: automatic and explicit generic copies,
source rebinding, closure capture, mutable struct receiver rejection, malformed
metadata, source/script DLL consumers and C# masks. Its full binding-ownership
suite passes all 94 checks, and the updated common-concepts chapter passes all
41 executable examples. All 57 qualified-effect/DLL/incremental regression checks
also pass against this checkpoint. The broader remaining-work list still applies.

The aggregate checkpoint, `/tmp/nemerle-immutable-generic-aggregates/toolchain`,
now builds runtime/compiler/macros/CLI/portable runtime/scripting. Generic array,
nested-array and payload snapshots preserve an immutability-constrained native
element type. Runtime copying validates a requested native layout, with cached
closed-type proofs, and rejects mutable arrays, mutable fields, init setters,
resource/finalizer hooks and reference-only layouts. Snapshot companion argument
mapping retains proven immutable parameters. All 47 focused source/script/DLL/CLR
checks pass, including readonly struct field copies and runtime rejection cases.
All 182 existing snapshot checks pass, including serial/parallel schema creation,
incremental rebuilds and C# consumers. All 42 common-concepts book examples pass.
The complete expanded immutable-policy suite subsequently passed all 147 checks
against this same paired toolchain, including all source/script, DLL and C# cases.
The remaining full-plan features below are not covered by this checkpoint.

The generic effect-bound checkpoint, `/tmp/nemerle-effect-generic-constraints/toolchain`,
builds compiler/macros/CLI/portable runtime/scripting against the updated runtime.
It checks instantiated nominal views and generic bounds on calls, method values,
type-only locals, fields and exported signatures. Qualified bounds use separate,
bounded metadata keyed by CLR constraint shapes, and require ordinary C# masks.
Nongeneric subclasses retain inherited callback-storage profiles during erasure
checks. All 79 qualified DLL/C#/incremental checks and all 17 malformed-metadata
checks pass. The full source suite found a false rejection of a known null value;
`nemerle-effect-null-transfers` is rebuilding a distinct null value-flow term and
its cache encoding. This checkpoint does not enable callable qualifications by
default or complete source handlers/CPS. The preceding nominal-view toolchain
also passed all 94 binding-ownership checks.

The null/value-flow follow-up now passes all 232 explicit callable-type source
and script checks on `/tmp/nemerle-immutable-native-copies/toolchain`. Known null
values have a separate effect-graph term; built-in null comparisons retain their
non-escaping identity views without allowing an erased reference to leave the
comparison. The preceding null-transfer toolchain passed all 28 generic DLL
checks and eight ordinary incremental-effect checks. Callable qualifiers remain
gated while the remaining type/value-profile audit and source handlers are unfinished.

The current `/tmp/nemerle-immutable-value-storage/toolchain` builds compiler,
macros, CLI and scripting against the same runtime. Provably immutable concrete
values now use the same native snapshot representation as constrained generic
values, including inherited readonly layouts and immutable array elements.
Value snapshots can initialize module/field storage; they do not grant nonlocal
storage to an explicit ownership policy. Immutable struct receivers remain
protected. All 161 expanded immutable-policy checks, 182 snapshot checks and
43 common-concepts book examples pass against this checkpoint. Mutable inherited
layouts, polymorphic snapshot schemas and the broader remaining work below are
still unfinished.

The next `/tmp/nemerle-inherited-snapshot-shells/toolchain` builds runtime,
compiler, macros, CLI, portable runtime and scripting. Nongeneric inherited
mutable layouts now use inherited snapshot companions, preserving private and
protected base data, readonly getters and cyclic back-references. Schema member
definition precedes compilation, with base companions compiled first. All 16
focused checks and the full 192 snapshot checks pass, including C#, separate
compilation and parallel/incremental schema generation. Generic hierarchy
preparation is being extended in `snapshot_hierarchy.n`; dynamic dispatch for
previously uncaptured runtime subtypes is still unfinished.

The `/tmp/nemerle-snapshot-builder-batch/toolchain` checkpoint builds runtime,
compiler, macros, CLI, portable runtime and scripting. All 28 focused checks pass:
generic and closed parents, nested mutable arguments, generic self-cycles,
recursive base arguments, nongeneric inherited layouts and snapshot constructor
visibility, in source and scripts, plus the existing library/C#/incremental checks.
The expanded inherited-generic library group also passes all seven checks,
including separate Nemerle compilation, C# readonly access and repeated builds.
The full snapshot suite stopped at `struct-resource`: copying an IDisposable
struct is rejected, but a typing retry loses the original reference-only
diagnostic and reports a generic missing-schema error. Preserving that reason
is required before this checkpoint can pass the full suite. The last validated
broad snapshot checkpoint remains the 192-check toolchain.

Hierarchy generation separates parameter environments, inheritance binding,
declaration completion and member filling. All referenced companions receive CLR
type/parameter builders before inheritance emission, including companions used
inside a parent's generic arguments. Inheritance emission records success only
after completion and retries without duplicating interfaces. Interrupted typing
does not populate or compile unfinished schema shells. Generated capture
constructors remain protected/private, with no implicit public constructor.
Dynamic dispatch for previously uncaptured runtime subtypes remains unfinished.

An additional 11-check group passes virtual getter overrides, shadowed base
fields, inherited generic library/C# access, and nested-generic repeated/edited
incremental builds. A runtime probe confirms the remaining polymorphic-field
gap: a base-typed field rejects an uncaptured derived instance even when its
companion already exists. `CopyDerived` now resolves the actual class's marked
companion, closes generic image arguments and checks assignability to the
requested snapshot shape. The paired
`/tmp/nemerle-snapshot-derived-dispatch/toolchain` builds runtime, compiler,
macros, CLI, portable runtime and scripting. All 13 focused checks pass,
including concrete/generic derived fields and shared instances reached through
both base and derived fields, in source and scripts, plus expanded library/C#
and incremental checks. Three probes also pass using the previous compiler's
emitted schemas with the new runtime.
Automatic generation/discovery for derived classes without an existing
companion is still required.

The later-case regression run confirms the same retry-diagnostic loss for a
resource class (`opaque-resource`). Failure reasons are now retained by the
schema cache rather than replaced with a generic error. The compiler-only
`/tmp/nemerle-snapshot-failure-reasons/toolchain` rebuild succeeds and all 13
focused checks pass, including resource struct/class diagnostics in source and
scripts and preservation of a derived self-cycle/shared references.
The later `object-subclass-no-slicing` check also requires the established
InvalidCastException when no derived companion exists; the new resolver's
missing-schema rejection has been adjusted to preserve it. A runtime rebuild
in `/tmp/nemerle-snapshot-retry-runtime/toolchain` succeeds for both CLR and
portable runtimes, and the missing-schema exception probe passes. The complete
215-check snapshot suite passes against this paired toolchain, as do all 161
immutable-policy checks. The shared-derived regression includes a self-cycle.
The common-concepts chapter now explains inherited generic snapshots and the
remaining runtime-subtype schema boundary. All 44 chapter examples compile and
produce their documented output against this toolchain.
All seven expanded library checks also pass after adding a consumer-defined
generic subclass of a library parent. Its generated companion calls the
imported protected capture constructor, retains inherited array snapshots and
preserves a self-cycle across the assembly boundary.

The next boundary probe, `inherited-abstract-getter`, confirms abstract getter
inheritance is still unsupported. Snapshot generation now preserves abstract
class/getter declarations and avoids instantiating an abstract capture result;
concrete derived companions provide the overrides. The
`/tmp/nemerle-snapshot-abstract-getters` compiler/macros/CLI/scripting rebuild is
in progress, with concrete/generic getters and an abstract indexer queued for
source/script validation. The 215/161/44-check toolchain above remains the last
fully validated snapshot/immutable/book checkpoint.

All 19 focused checks pass on the abstract-getter toolchain (concrete/generic
abstract getters, abstract indexers, existing generic/virtual inheritance and
shared cycles, plus the existing library/C#/incremental checks). The expanded
abstract library probe then exposes a late-member issue: a child's inherited
member map was initialized while the parent's reserved companion was empty.
An inferred-return factory therefore cannot find its abstract getter to override.
Companions now refresh inherited members after the parent is populated, retaining
all overloads and preserving child-owned declarations. The
`/tmp/nemerle-snapshot-inherited-member-refresh` compiler/macros/CLI/scripting
rebuild succeeds. All 27 focused checks pass, including abstract indexer
overloads, a consumer-defined subclass of an abstract library parent, C# reads
and rejected writes through abstract getters, and parallel/incremental builds.
The overload fixture uses array reads/arithmetic: opaque CLR calls remain
conservatively effectful, so String.Length is not assumed pure by that test.

Automatic subtype discovery is now being added before CLR finalization. Its
first eligibility pass handles source subclasses with field-only layouts,
including recursive fields and generic argument shapes supported by ordinary
snapshot generation. Resources, opaque external layouts, reserved-name
collisions and subclasses with unproved getter projections are skipped rather
than introducing compilation errors into unrelated code. Tests now cover
unseeded base-typed fields and generic subclasses, plus resource/opaque runtime
rejections. `/tmp/nemerle-snapshot-data-discovery` is rebuilding; these cases are
not yet claimed validated. Getter projection and broader runtime generic-argument
schema discovery remain required for the full feature.

The data-discovery compiler/macros/CLI/scripting rebuild succeeds after making
the imported-companion predicate's IMember argument explicit. All 26 focused
checks pass, including unseeded concrete/generic/transitive subclasses,
resource/opaque rejections, library/C# checks and unchanged/edited incremental
regeneration of companions not named in a method's IL. Nullable reflection reads
in fixtures now use conditional access and still assert the expected field values.
A further sealed-readonly subtype probe reveals a runtime representation mismatch:
native immutable images do not inherit the requested base companion. CopyDerived
now forces a companion at the root while retaining native generic argument images.
The CLR/portable runtime rebuild in `/tmp/nemerle-snapshot-discovery-native-image`
is running; concrete and generic native-subtype regressions remain to validate.

Both CLR and portable runtime builds succeed, and all 30 focused checks pass,
including concrete/generic readonly sealed subtypes reached through base
companions and preservation of native generic argument images.
An unrelated-generic-layout probe then exposes a false positive: scanning all
subclasses of Parent[T] attempted schemas for unused Parent[Handle] and
Parent[object] classes while copying Parent[int]. Eligibility now checks actual
parent arguments and explicitly excludes native handles/reference-only types
before native-layout proofs. `/tmp/nemerle-snapshot-discovery-parent-arguments`
is rebuilding, with unused resource/opaque/pointer subclasses queued for validation.

The parent-argument compiler/macros/CLI/scripting build succeeds and all 32
focused checks pass. Its full snapshot run is in progress; all 161 immutable-policy
checks pass against that paired toolchain. A mixed native/companion tuple probe
then confirms an identity split (ReferenceEquals returned False). Native immutable
references now participate in the context's memo table, so incompatible static
views reject in either traversal order instead of silently duplicating a source.
`/tmp/nemerle-snapshot-native-view-sharing/toolchain` builds both runtime targets;
the two rejection orders and compatible native-reference sharing are being tested.

All 240 full snapshot checks and 161 immutable-policy checks pass against the
parent-argument toolchain. The new native-sharing runtime passes all 26 focused
checks: incompatible views reject in both tuple orders, compatible native/array/
tuple sharing is retained, and library/C#/parallel/incremental groups pass.
The common-concepts chapter documents the compatible-view requirement and is
being rechecked against the new runtime.

The remaining getter-discovery proof needs to be captured before T3 rewrites
typed trees (`typer.n`, beside EffectAnalysis.Collect). Retaining the tree itself
would be unsafe; the current parsed SnapshotGetterBody is intentionally separate.
Incremental getters may reuse IL without typing, so a proof also needs validated
cache persistence or a targeted recheck. No getter is auto-discovered solely from
an unannotated source method's apparent purity.

## Implemented and exercised

This section records historical implementation stages. Statements below such
as "not implemented" describe those stages, not the current compiler. Use
[Current verified checkpoint](#current-verified-checkpoint) and
[Outstanding work](#outstanding-work) for current status. In particular,
candidate 91 passes compiler-derived access discovery, higher kinds, source
handlers, callable effect types and separate-compilation tests.

- `pseudo T,U;` binds ordinary type parameters on the next function/type, including local functions. It normalizes
  to the existing parameter-list AST before declaration classification. Concrete names elsewhere are unaffected.
- `<{ ... }>` has distinct lexer markers and supports expression/statement block scope and file/member declaration
  insertion. `[Nemerle.Internal.MacroZone] macro Name(context,body)` adds a parser-stage provider selected by the
  first name in a zone. Providers receive raw grouped tokens and can return expression/member ASTs or replacement
  tokens, with insertion-context checks and ordinary visibility/hygiene. Provider lookup is separate from ordinary
  macro calls, so it introduces no surrounding grammar keywords or call-name interception. Parser-stage inputs
  invalidate incremental IL reuse. The language server records provider hover/navigation facts. Existing quotation
  syntax is unchanged.
- Compiler-support runtime for type-identity/signature access registration, stable resolution, concurrent late
  registration, and conflict rejection. This is not yet automatically populated by compiler-generated schemes.
- Compiler-support effect machine: immutable continuation frames, deep handlers, multiple resumptions, explicit
  bind/handler delimiters, abort, enclosing-handler dispatch, delayed calls/resumptions, captured exception
  catchers, and an iterative execution loop. Catchers are reinstated independently on each resumption; handler
  clauses execute under enclosing catchers. Discarding a resumption descriptor does not execute its body. Source-language
  effect syntax is not yet lowered into this runtime.
- Initial source effect checking for named methods with `\ {...}`: symbolic set parsing, exact annotations,
  recursive/forward-call fixed points, ordinary CLR calls conservatively classified as IO, shared-state accesses,
  explicit throws and catch-all removal, and source locations for contributing effects. Inferred summaries
  are emitted and consumed across library boundaries, including unannotated compilations with the current runtime.
  Callable-argument rows flow through lambdas, aliases, local captures, recursion, CLR delegate conversion, and
  separate compilation. Inherited latent rows are matched to implementation parameters by position, independent
  of metadata row spelling. Opaque CLR calls conservatively retain callable-argument effects. Fresh immutable field
  initialization is distinguished from mutation of existing storage; finalizable allocations contribute IO.
  The foundational runtime can still bootstrap without these summaries. Explicit latent-effect type annotations,
  complete escaping function-result contracts, and algebraic operation/handler syntax are not implemented.
  Source factories now retain a returned callable's origin separately from the factory's
  execution effects. This handles immutable aliases, branches, explicit returns, local
  functions, captured callback specialization, and CLR delegate conversion. Creating an IO
  closure can remain pure; calling it contributes IO. Missing/recursive return schemes and
  imported factories without a result contract remain conservative. Result schemes are not serialized into incremental graphs yet, so factory
  files and consumers without a complete effect graph are rechecked on incremental builds.
  The returned-callable stage passes all 123 effect checks, all eight incremental
  checks, the 13 executable functions-chapter examples, and compiler/macros self-build.
  DLL result metadata now separates factory execution from returned-callable invocation, with
  independent rows for captured factory callbacks and callbacks supplied at invocation. Native
  functions, generic factories and CLR delegates retain these contracts across separate compilation;
  absent metadata remains conservative. Compiler-generated result metadata is reserved to prevent
  a source attribute from overriding inference. The dedicated immutable-policy suite passes all
  55 checks, the common-concepts chapter passes all 39 examples, and the original ownership source
  cases pass. Its control-flow macro fixture was migrated to explicit retained compiler references;
  its remaining checks pass too. The result-contract stage passes compiler/macros/CLI/scripting
  self-build, all 134 effect checks, all eight incremental checks, all 94 ownership checks, and
  all 242 ownership-contract checks. The immutable layout proof now checks private base fields
  with generic substitution, rejects CLR init setters, and retains the restriction on potentially
  mutating struct receiver calls. All 67 checks in the expanded full policy suite pass, including
  inherited generic layouts, C# init setters, struct receiver rejection, scripts and separate compilation.
  Incremental builds persist semantic call graphs, re-solve reused
  callers after callee body changes, retain callback specialization in frozen external-call summaries, and
  recompile safely on corrupt/incomplete graph data. The formula kernel also provides principal Boolean-algebra
  unification; explicit higher-order source type constraints are not yet wired to it.
  Work in progress: parenthesized callable type qualifications normalize to an internal type marker.
  Compiler type roots carry their constraint and retain it through generic substitution and DeepFix.
  This syntax deliberately reports an unsupported-checker diagnostic until argument, assignment,
  return, variance, erasure, and DLL-boundary checking is connected. It is not an accepted purity promise.
  `check-effect-types.py` defines the source/script acceptance cases for that work and is not yet
  part of bootstrap acceptance. The foundation compiler/macros/CLI/scripting rebuild passes;
  non-callable qualifications are rejected in files/scripts and a valid callable qualification
  reaches the deliberate checker gate. Value-flow requirement nodes are now collected for locals,
  assignments, conversions and call arguments, with variance-aware signature checks after inference.
  Their cache encoding deliberately falls back to source checking. A loader build exposed an
  unfinished generated return-slot type; collection now reads available slot types without forcing
  incomplete expression types, and the corrected compiler/macros/CLI/scripting chain rebuilds.
  Return requirements, array/tuple elements, readonly field initialization, casts and typed cell aliases
  are now checked. The test-only `NEMERLE_EFFECT_TYPES_TESTING=1` switch exercises this unfinished
  checker; default file/script compilation still rejects qualifications. Its first 68 source/script
  cases pass, including higher-order variance and typed generic-list reads, and the default gates pass.
  The ordinary effect/DLL regression also passes. A new generic-constructor counterexample exposes
  an outstanding erasure hole: an unconstrained T can be forged by casting an IO callback through
  object, then read as a qualified field after instantiation. Generic parametricity/creation summaries
  and their DLL contracts must close this hole before qualifications are enabled by default.
  The counterexample also passes a falsely pure caller and prints IO at runtime in testing mode.
  Source class-parameter cast summaries reject the direct case. Per-method forging/erasure risks
  now propagate through generic call bindings to a fixed point, and parameter-result projections
  preserve identity helper contracts. All 80 source/script development checks pass, including
  indirect helper casts, generic ref writes, erased collection mutation, safe boxes and identity.
  Safety summaries are attached to the committed method attempt and class summaries are rebuilt
  from them. Generic source files currently disable IL reuse until their safety graphs are persisted.
  A versioned metadata codec, class/method safety attributes, and an imported result-projection
  reader rebuilt with the runtime/compiler/macros/CLI/scripting chain. All 12 separate-compilation
  checks pass with the source hidden: safe identity and boxes work, while unsafe constructors,
  factories, ref writes and collection erasure fail, in both files and scripts. Open virtual dispatch
  now conservatively discards implementation-only generic safety and result projections; both
  source/script regressions and the hidden-source DLL regressions pass after rebuilding.
  Four source/script checks reject hand-written safety attributes. Five foreign-DLL checks reject
  unsupported versions, invalid/repeated parameter indices, invalid result projections, and missing
  safety metadata without internal compiler errors.
  Concrete callable qualifications now have a bounded versioned member-signature codec, late
  method/field metadata emission, and signature restoration during CLR import. Restored types are
  cloned rather than modifying shared CLR type roots. The first chain rebuilt, but boundary tests
  exposed an attribute-name mismatch: nested CLR names use `+`, so the reader skipped the contract.
  The corrected reader, metadata emission for abstract/interface declarations, and an unsupported
  compiler-feature marker for C# are rebuilding. Hidden-source tests cover parameter/result/field
  and nested generic qualifications, writes, unrelated callable types, malformed paths, and ordinary
  C# mask wrappers. These checks have not passed yet.
  The corrected reader passes 14 file/script checks for qualified parameters, method/interface
  returns, field reads and field writes. The next nested-generic case exposed a metadata-pass
  assertion on a synthetic method without a CLR body; the pass now filters non-emitted members.
  Malformed import errors are retained on the member and reported on use rather than being lost
  in speculative loading. Iterative, cycle-aware type traversal replaces silent 64-level truncation
  when detecting qualifications and generic risks. Property feature markers and deep-type checks
  are added. This combined follow-up is rebuilding; nested generic, malformed-path and C# mask
  acceptance remain unverified.
  All nine malformed import checks pass after member-use diagnostics were introduced. Direct C#
  field/method access and interface implementation correctly report `NemerleEffectTypes`; ordinary
  mask wrappers compile. The property fixture exposed late external attributes on created CLR
  properties. The adapter now persists those attributes with external constructor references; its
  full Mono/CoreCLR platform suite passes, including resources and signing. The test runner now
  includes all production adapter sources.
  Return checking now distinguishes a virtual method's own implementation from virtual dispatch.
  Inherited parameter/result qualifications are checked with class/method substitutions, and
  ancestor contracts are followed through source and external abstract override chains. A probe
  confirmed that an unannotated intermediate abstract override previously hid a pure ancestor.
  A separate C# probe confirmed the same gap for feature markers; overrides now retain inherited
  qualification feature requirements. The combined override/property corrections are rebuilding.
  The override build passes superclass result inference, generic substitution, parameter widening
  and rejection of narrowing. The transitive abstract-body effect checks pass in files/scripts,
  along with the existing effect DLL regression. Interface qualification checking exposed use of
  a class-only substitution API; it now uses implementation-specific interface instantiations.
  A separate probe exposed aggregate erasure: a generic container could be erased and its callback
  replaced while the callback's qualified type survived. Safety summaries now distinguish root
  value erasure from aggregate storage exposure, including helper propagation and version-2 DLL
  records. Version-1 records conservatively lack the new guarantee.
  Twenty focused file/script checks pass for this distinction, generic and multiply instantiated
  interfaces, abstract overrides and virtual qualified results. The 70-level invariant-type stress
  case then timed out: bidirectional checking revisited the same type pairs exponentially. A
  reference-identity pair cache now bounds repeated work; qualification discovery also uses identity
  rather than structural equality, which omits qualifications. Compiler-generated attributes now
  use the persistence adapter too; direct construction had bypassed the late-property fix. These
  follow-ups are rebuilding. Deep-type, complete DLL/property and final C# acceptance remain pending.
  The pair-cache and attribute-path rebuild passes all 124 source/script checks, including both
  70-level depth cases, and all 20 generic DLL checks. Property reads work; the next negative write
  fixture exposed missing `Parm.required_type` on setter calls synthesized by T2. Effect collection
  now falls back to the instantiated callee signature. That rebuild passes all 132 source/script
  checks (including qualified tuple/array returns) and all 34 qualified DLL/C# boundary checks.
  Six C# checks cover fields, methods, properties, direct interface implementations, indirect
  overrides and ordinary mask wrappers. Default qualifications remain deliberately gated.
  Additional probes identify two remaining gaps before enabling qualifications. Reference calls
  were checked only as inputs: an unqualified `ref` function could replace a qualified caller's
  cell. Reference arguments now check both directions; `out` checks the written result, stores use
  their logical element type, and overriding out parameters preserve output variance. New source,
  script and DLL tests are added; this reference-contract correction is rebuilding.
  Generic static field access also bypasses constructor-based class safety. The reproducer is
  `/tmp/nemerle-static-effect-probe/main.n`; source regressions include safe static storage, direct
  static forgery and forgery through a generic helper returning a container. Generic type uses
  (static members as well as constructors) must enter safety summaries, propagate class risks
  through helper substitutions, and be checked at qualified uses. This work is still outstanding.
  The reference-contract toolchain (`/tmp/nemerle-effect-reference-contracts/toolchain`) passes
  all 16 new file/script checks: compatible references, broader-write rejection, callee-body
  enforcement, out covariance, and qualified logical-cell aliases. All 42 qualified DLL/C# checks
  also pass, including the four new ref/out boundary cases. The previous paired toolchain passed
  the full 132-case source/script set and default gates; the complete expanded set has not been
  rerun and now includes the deliberately pending generic-static regressions.
  Next, generic safety needs explicit type-use records alongside call records. Record constructor,
  generic static-field and instantiated member-owner types; merge source-class risks into the
  safety fixed point and substitute them through helper type arguments. Otherwise a helper returning
  `List[U]` from a generic static field hides a class's forging risk from a qualified caller. Preserve
  the safe-static case and the root-callable-erasure case. Use interface-aware parent instantiations,
  not the class-only substitution API. Also audit qualifications introduced by closed generic bases
  and their preservation across compiled class signatures before enabling the feature.
  Full callable type contracts, wider generic parametricity and CLR boundary validation remain
  incomplete; qualification syntax remains gated by default.
  Full first-class qualification enforcement and DLL-boundary checking remain incomplete.
  The static-storage correction is now implemented but awaiting its paired build and regression
  run. CLR generic static slots erase source effect qualifications on substituted class arguments;
  qualifications written directly on the field or property remain enforced. Static parametric
  methods retain their argument contracts. Generic safety summaries now record instantiated
  instance-owner types and propagate static reads/writes through helper methods. Member signatures
  are reconstructed after inference so cached pre-inference types cannot restore an erased bound.
  New regressions cover shared static aliases, explicit static contracts, static properties and
  parametric methods. Higher-order callable erasure also checks contravariant callback inputs:
  boxing a function must not discard a qualification that its implementation requires of callers.
  These changes remain behind the development gate until the tests and broader audit pass.
  The static-contract toolchain builds compiler/macros/CLI/scripting and passes the new direct
  shared-slot and inferred-slot rejection cases, explicit field/property contracts, parametric
  static calls, and both higher-order erasure cases in files and scripts (18 checks). Its DLL
  regression found an incorrect reconstruction of constructor expressions as void; the correction
  retains their inferred instance type and is rebuilding as `nemerle-effect-static-instances`.
  A duplicate focused test process exited 137 while four suites ran concurrently; use fewer
  simultaneous compiler processes for the next acceptance run. No default feature gate was removed.
  The constructor-corrected static-instances toolchain passes all 28 generic DLL checks and all
  42 qualified DLL/C# checks. Generic boxes and delegate/container construction now retain their
  object types. A new source counterexample confirms that the inherited-contract early exit missed
  qualifications supplied solely by a closed base argument. The checker and inherited CLR feature
  marker now inspect instantiated base signatures; this correction is building separately as
  `nemerle-effect-inherited-arguments`. Class-supertype metadata preservation remains outstanding.
  The inherited-arguments toolchain now passes all 182 source/script checks, including the new
  closed-base and closed-interface contracts, static erasure, callable variance, references,
  delegates and bounded deep-type checks. Its existing 42 qualified DLL/C# checks also pass.
  Supertype metadata preservation is now implemented but unvalidated: sparse type-level contracts
  identify each inherited CLR instantiation by its assembly-qualified erased shape, avoiding
  dependence on interface reflection order. The importer restores both direct and transitive
  supertype tables and validates malformed type metadata when the type is used. The runtime
  attribute now permits class/struct/interface targets. The expanded acceptance includes four
  separate-compilation inheritance cases, a closed-generic C# override, and three malformed class
  contracts. `nemerle-effect-supertype-contracts` is building these changes; the gate remains.
  The supertype-contract toolchain builds all requested stages, including portable runtime, and
  passes 13 malformed foreign-metadata checks (the previous nine plus class version, position,
  duplicate-position and depth-limit diagnostics). The first valid separate-compilation case
  exposed dynamic-versus-saved assembly-name differences. Root scopes now use a relative `self`
  identity for the contract's assembly, a stable core-library identity, and external simple names
  plus strong-name tokens without producer runtime versions. The qualified DLL producer now has
  an explicit assembly version. This identity correction is rebuilding as
  `nemerle-effect-supertype-identities`; valid class-contract roundtripping is not yet proven.
  The identity toolchain now passes all 182 source/script checks and all 55 expanded qualified
  DLL/C# checks. Versioned class and interface contracts roundtrip, distinct interface bounds
  remain separate, incompatible overrides fail, C# cannot override the closed generic contract,
  and ordinary masks remain callable. The new import-cache toolchain also builds every stage.
  Imported qualification handles now mark their consumers for source rechecking, including
  repeated uses and members whose declaring type supplies the inherited contract. Two-file
  incremental checks pass; the previous toolchain also conservatively rechecked this fixture,
  so it is additional regression coverage rather than proof of a newly reproduced cache failure.
  Malformed metadata and ordinary incremental reuse are being rerun against this cache change.
  Revalidation against the reference-contract toolchain passes all 54 ownership cleanup checks
  (including async, iterator disposal, moves and throwing cleanup) and all 67 immutable-policy
  source/script/DLL/CLR checks. These do not establish completion of partial moves, affine
  escaping closures or policy-bearing fields; those remain in the implementation list below.
- Compiler-support synchronization segments use the storage object's CLR monitor, deduplicate aliases, support
  suspension/reacquisition and exception-safe disposal, and permit suspended transfer to another thread.
  An initial post-closure lowering pass automatically protects instance/static fields, captured cells and arrays,
  releases the segment around calls, and reacquires storage on subsequent accesses. Native/script tests cover
  concurrent increments, call boundaries, evaluation order, exceptional exits, filters, iterators and async.
  Ownership flow records a conservative per-access uniqueness proof across its fixed point; it omits array
  guards for proven owned/exclusive storage, retains them for potentially shared nested arrays, and does not
  treat ordinary CLR mask parameters as checked exclusive inputs. Generated-method inspection verifies those
  distinctions. Compiler self-build exposed and reproduced two IL placement bugs (filters and inlined iterator
  loops), both corrected. Monitor diagnostics then identified an inverse static-owner/array acquisition order in
  generated macro-context `Get`/`Clear`; matching the order let the toolchain complete a self-hosted parallel
  build, including scripting. Repeated parallel macro-heavy compiles are now an acceptance gate. A threaded
  managed-reference test reproduced missing storage-identity propagation (lost updates in script execution).
  A one-shot thread-local root handoff now passes native/script tests for fields, arrays, forwarding, out
  parameters, struct receivers, constructors (including generic constructors), null receivers and failed type
  initialization. Mixed direct/ref updates verify actual monitor identity for direct, virtual, interface,
  explicit-base, generic, static-field and captured-cell calls. The handoff initializes the actual target type
  before publication, preserves nonvirtual dispatch, checks generic method arguments, forwards incoming roots,
  and closes exceptional unconsumed handoffs on the caller's next access or cleanup. A self-hosted toolchain
  build and the full snapshot regression suite pass. Persisted constructor metadata uses an exact substituted
  runtime signature lookup because the persisted CLR emitter rejects constructor ldtoken operands.
  Typed per-target delegate lowering passes mixed-update, multicast operand evaluation, return/out, exception,
  exception-filter and null-receiver tests in files and scripts, and a subsequent full self-build passes.
  Cross-DLL native calls and a runtime-only C# consumer verify ordinary wrappers and the raw ref ABI; foreign
  refs without an owner use a conservative gate, not a claim of coordination with uninstrumented CLR field
  accesses. The full synchronization matrix, 242 ownership-contract checks, 39 cell-reference checks, 135
  snapshot checks, embedded-host/saved-artifact checks and 34 chapter02 examples pass. The book renders with
  the pinned mdBook executable without Cargo.
  A nonmutating use analysis now omits guards for fresh readonly local arrays whose references never escape;
  returned, aliased, reassigned, passed and potentially shared nested arrays retain guards. Method-body
  inspection and a 20,000-allocation loop verify this distinction. Mixed GetValue/SetValue/indexer updates
  reproduced a missing candidate case (3,960 rather than 4,000); the corrected lowering passes in both modes.
  Immutable array-shape-only reads omit guards while GetValue/SetValue retain element protection; native/script
  method-body and mixed-update tests pass. Ref-like receivers are not boxed for root handoffs. Address lowering
  preserves ref-returning assignment targets and invokes them before the RHS; Span, ReadOnlySpan and an invalid
  index with an observable RHS pass in both modes. All ten .NET interop chapter examples pass after that fix.
  The paired toolchain then passes all 105 checks in the full synchronization suite, including the repeated
  parallel compiler and runtime-only cross-language deployment checks.
  Writable ref-returning elements and overloaded static ref-returning CLR calls can be passed onward as managed
  ref arguments. Readonly returns and ordinary value calls remain rejected. Returned addresses are captured once
  before later arguments, retained in compiler-managed byref locals and reused for dispatch/storage; loading their
  contents and assigning through them respect value/reference element types. A C# fixture reproduced duplicate
  receiver evaluation and reversed argument order before that fix; 16 focused native/script checks now pass,
  including reference-type stores. Readonly span-of-struct field reads exposed another invalid-IL case. They use
  value copies for readonly access; the emitter uses the substituted typed result rather than a reflected open
  generic parameter when loading a returned reference. Imported properties honor readonly return metadata instead
  of treating every byref getter as writable. The combined correction passes focused native/script checks for the
  previously failing struct read, rejected readonly assignment, writable ref arguments, evaluation order and
  reference-type stores. All 160 executable book examples and all 121 checks in the expanded synchronization suite
  pass against this final combined toolchain. Ignoring a generic ref-return result also passes in files and scripts.
  The subsequent bootstrap built both compiler stages, Nitra, scripting and the language server. Extension
  packaging passed with network access, and the packaged server answered initialization. Full bootstrap
  acceptance still remains. The full-book rerun passes all 160 executable examples.
- Ownership front end and initial typed checks: standalone nominal `rule` metadata, typed `decl` locals,
  with the modes `owned`, `shared`, `exclusive`, and `immutable`. Immutable bindings preserve their
  declared CLR type and require initialized, provably immutable data. The recursive layout check accepts
  scalars, immutable tuples/snapshots, sealed readonly data classes and readonly-data structs. It rejects
  mutable fields, mutable descendants of readonly fields, open polymorphic types, unconstrained generic
  values, native handles, and resources. Immutable values can escape and be captured; captured bindings are
  rechecked for writes and ref/out escapes. Methods on non-scalar value-type receivers remain conservative.
  Immutable policies are validated on parameters and across DLL boundaries; reads of checked immutable
  captures no longer introduce a spurious State effect. All 67 dedicated file/script/DLL/CLR checks pass.
  These modes provide
  ownership transfers, shared/exclusive borrowing and reborrowing, alias lowering to the original local cell,
  initialization/move joins, forward/backward-jump edges, cleanup edges through finally, and exception-path checks.
  Inlined local calls and compiler-generated loops are checked at their call site, with a monotone fixed point for
  tail-recursive loop transfers. Escaping closures still require a declared contract.
  Source and script tests also consume compiled rule metadata.
  Generated drop flags provide scope cleanup and ownership transfer for IDisposable resources, including reassignment
  and exceptional exits. Flags persist with their resources in async/iterator state machines; suspension is distinct
  from a logical scope exit. Tests cover resumption, exceptions, moves, early/repeated iterator disposal, and disposal
  before enumeration starts. This is still an initial subset: nonlocal policy storage, partial moves, inferred
  call contracts, and escaping closures are not complete. Unsupported operations are rejected conservatively.
- Named effect masks (`effect Work { IO + State }`) compose formulas through normal source name lookup.
  The compiler rejects cycles and preserves the expanded formula in DLLs, including when a public mask
  uses private dependencies.
- Named shared and exclusive parameters carry their contracts in parameter metadata. The compiler checks callee
  mutation and escapes, caller arguments and temporary loans, and inherited signatures. Loans last through
  evaluation of later arguments and are released on unwind. Static and reference-type instance methods,
  including virtual and interface methods, can consume owned parameters. The caller keeps cleanup active until the callee acknowledges entry, including
  when CLR type initialization fails or the receiver is null.
  C# sees the ordinary library mask; direct calls to the qualified method require compiler support.
  Metadata-aware handoffs resolve the actual override/interface target after receiver and argument evaluation,
  finish its type initialization before publishing the frame, and preserve explicit base dispatch. Input and
  result frames use the actual target's checked identity. Captured operand temporaries retain the original
  cleanup-flag identity when a call both consumes a resource and returns ownership.
  Class overrides and interface implementations now share a contract-enumeration API: parameter modes, owned
  and borrowed result contracts, mask status and inherited effect contracts are all checked. Previously the
  interface-only list missed class overrides, allowing result/effect contract erasure. Source and DLL negative
  tests reproduce that omission and now reject it. The expanded dispatch suite passes 79 native/script/DLL/C# checks,
  including generic and explicit interface dispatch, null calls, evaluation order, base forwarding and cleanup
  failures. The existing ownership-contract suite passes 242 checks and the effect suite passes 86; additional
  checks cover class-override latent-row renaming through foreign DLL metadata. The ownership book chapter
  passes all 36 examples, including virtual ownership and owned results with managed-reference arguments.
  Compiler-managed address capture now supports virtual owned results with ref/out operands. Address aliases
  retain known storage roots and incoming-reference provenance for synchronization handoffs. Native/script
  tests cover scalar and reference-valued ref operands, out operands, repeated aliases, address selection before
  later argument evaluation, invalid-index ordering and direct/forwarded mixed threaded updates (4,000 each).
  All 121 synchronization checks also pass with address-alias lowering. The paired runtime, compiler, macros,
  CLI, portable runtime and scripting loader self-build successfully with the new compiler. Post-self-build
  checks pass: 23 dispatch/interop checks, 14 synchronization checks and all eight embedded scripting/API/parity
  groups. Existing generated-script debug-location warnings remain unchanged from the earlier baseline. The
  updated HTML book renders without Cargo.

- Owned result contracts use `[Nemerle.Internal.OwnedResult]`. Returning paths produce fresh storage or move
  an owned binding into a checked result frame. The caller claims cleanup after the callee returns successfully.
  Pending results are disposed if callee cleanup throws. Explicit returns, branches, consuming-parameter returns,
  property getters, separate libraries, and the C# boundary have targeted checks.
- Borrowed result contracts use `[Nemerle.Internal.BorrowedResult(index)]`. The zero-based index identifies a
  shared or exclusive parameter of the same type. Returned borrows must refer to that source and retain its mode.
  Caller bindings retain the source loan until their scope ends. Forwarding helpers, explicit returns, cleanup
  exceptions, and separate compilation have targeted checks. Rebinding an exclusive local requires fresh storage
  or a proven-exclusive ownership transfer.

- Explicit CLR ownership wrappers use `[Nemerle.Internal.OwnershipMask]`. The body keeps its source ownership
  checks, while calls use an ordinary CLR signature. Owned inputs are adopted on method entry. Owned outputs
  remain protected through wrapper cleanup, then pass to the CLR caller. Borrowed outputs become ordinary CLR
  references. A C# consumer exercises shared inputs, borrowed outputs, consumed inputs, and owned outputs.
  Self-tail-call lowering preserves mask parameter cleanup.

- Prefix `copy value` supports immutable scalar values and deeply copied one-dimensional arrays.
  `FrozenArray[T]` provides read-only CLR indexing, preserves shared inner arrays, and supports nulls.
  The compiler permits snapshots of owned/shared array sources without moving or escaping the source.
  Tests cover native sources, scripts, separate compilation, and C# reads/write rejection.
  Unknown element representations and reference-only resources are rejected. Tuple snapshots map element
  types, use readonly capture constructors, and preserve cycles through reference tuples and shared elements.
- Data classes directly extending object and user-defined structs receive nested immutable companions. Copies include
  private fields, preserve object/array cycles and reference sharing, and do not run source constructors.
  Snapshot property getters are rechecked as pure over immutable fields; setters and ordinary methods are
  omitted. Companions are reused across DLL boundaries and readable from C#. Disposable/finalizable objects
  are rejected, and runtime subtypes are rejected rather than sliced. Generic companions distinguish source and snapshot arguments, so generic fields
  can change from mutable arrays to frozen arrays. Recursive instantiations, DLL consumption, C# nested-write
  rejection, and parallel incremental rebuilds are exercised. Inheritance and opaque object-typed fields
  still require further implementation.

- Explicit lexical local references (`def view = ref value`) resolve to the same local storage identity.
  Type-changing flow, assignment/initialization checks, closure capture, and ownership policies all use
  the original cell. Aliases introduce no CLR wrapper, value copy, or second cleanup obligation.
  Typed aliases (`def view:int = ref value`, also mutable aliases) constrain the same stable cell type rather than
  creating a converted copy. Type inference commits equality before comparing fully fixed shapes; widening and
  narrowing are rejected. Whole-scope assignment facts reject typed views of type-changing cells, including
  changes seen by nested functions; untyped aliases retain ordinary flow dispatch. All 73 cell-reference checks
  pass in files/scripts and across an escaped-closure DLL boundary, covering generic, uninitialized, array/span,
  readonly, move and shared-borrow cases. The updated ownership/common-concepts chapter passes 37 examples.
  Logical references now also select stable module/static fields, object fields and array slots. Receiver/index
  operands are captured once, and a discarded address probe validates null/bounds at declaration without reading
  the cell. Closures retain heap-safe receiver/index recipes rather than CLR managed pointers; struct field chains
  preserve their original local, object or array storage. Readonly paths reject writes, constants have no cells,
  and mutable field aliases request snapshots when assigned to ordinary def bindings. Native/script checks cover
  location selection, closure capture, generic field substitution, readonly struct paths, CLR ref arguments and
  escaped closures across a runtime-only DLL boundary. Property/accessor cells,
  type-changing module containers and ownership projection loans still require further work. A reference into
  struct this cannot escape its defining function. Owned receiver projection currently fails the existing
  ownership escape check instead of silently retaining an untracked alias.
  The paired compiler/macros/CLI/scripting rebuild passes; all 73 prior local-reference checks and all 38
  updated chapter02 examples pass, and the HTML book renders without Cargo. All 121 synchronization regression
  checks pass, including mixed threaded updates, coroutine/delegate paths, repeated parallel macro-heavy builds,
  cross-DLL reference-root coordination and runtime-only C# callers. Additional native/script lifetime checks
  permit selecting an object field through a ref object parameter while rejecting escaping fields inside a ref
  struct parameter. Native ref/out parameter aliases now reuse the original parameter cell and its existing
  closure-lifetime checks. Fourteen targeted native/script checks pass for reads, writes, generic parameters,
  forwarding through alias chains, out assignment and escaping-closure rejection; the escaped-local-closure
  DLL regression also passes. Full reference-suite revalidation against this paired toolchain passes: 85 local
  reference checks and 66 nonlocal reference checks, including files, scripts and escaped-closure DLL consumers.
  Default-copy recognition now resolves direct mutable field/property reads and array/indexer
  selections before choosing their immutable snapshot shape. The parser applies the same selection to file-state
  inference and emitted initializers. A paired compiler/macros/CLI/scripting rebuild passes after six scripting
  host/session captures were made explicitly mutable. Targeted native/script checks pass for field/property/array/
  indexer snapshots, readonly rejection, single receiver/index/getter evaluation, explicit mutable retention and
  source-class elements. A reduced library-only macro-local schema fixture exposed a missing emit-builder
  internal error in serial and parallel modes. Macro expansion now propagates ParallelConflict retry signals instead of masking them as user
  errors. IgnoreConfusion macro-exception traces located the remaining failure: a library's earlier source type
  was already finalized, and its emit builder discarded, before a later method requested a nested schema. A
  subsequent change keeps ordinary emit builders open through method emission, drains finalization
  hooks to a fixed point, and then finalizes value types before the other ordinary types. Auxiliary emission
  retains its existing order. The reduced library/consumer gate now passes in both serial and parallel modes.
  All 162 snapshot checks pass against this paired toolchain, including the new direct-storage cases and DLL/C#
  consumers. An iterator compile timed out once under the concurrent self-build; it did not reproduce in twelve
  subsequent parallel compiles or the ten focused synchronization checks, and the stress-built iterator runs.
  Keep this observation in the final bootstrap/parallel acceptance audit.
  Runtime self-build passes after eleven reference-retaining generic-element/frame captures were made mutable;
  six corresponding scripting host/session captures were also migrated. Compiler self-build identified 316
  additional reference captures, now explicitly mutable, across fifty files; later attempts identified further
  AST/token/location captures, also migrated. Typed method-group assignments exposed lost expected callable context in storage classification. A subsequent
  source fix preserves expected function/delegate signatures while leaving shape-changing snapshots unconstrained;
  local/file method-group regressions pass against the successfully rebuilt compiler containing that fix.
  The complete host runtime/compiler/macros/CLI/scripting chain now self-builds, with the CLI/loader completion
  continued from the successfully rebuilt compiler and macros. Compiler bookkeeping retains ordinary location,
  token, AST and scratch-array values explicitly; tuple reads use one retained temporary where the bootstrap
  compiler cannot parse mutable tuple destructuring. Macro source captures and CLI option/version captures were
  migrated too. Internal `_N_reference_capture` macro binders preserve foreach direct-pattern and using semantics
  without changing user bindings to mutable; ownership/lifetime checking still sees the underlying expression.
  Six native/script binder checks pass, together with the snapshot DLL/C# and serial/parallel schema gates.
  Typed local/file method groups, delegate conversion, generic inference and receiver-once evaluation pass;
  ordinary local and file-level labeled blocks retain their syntax. An explicit block-return jump in a file-state
  initializer remains rejected by the pre-change compiler too; that pre-existing boundary was not broadened.
  Post-self-build checks pass: all 85 local references, all 66 nonlocal references, and the rebuilt .NET Standard
  runtime. The completed loader toolchain also passes all 182 snapshot checks, 121 synchronization checks,
  91 effect checks, 242 ownership-contract checks, 54 resource-cleanup checks, and 164 executable book examples.
  The final full bootstrap remains outstanding.
  Direct mutable/policy-cell to def assignments now request snapshots, including typed bindings, local
  tuple patterns, and file-state inference. Mixed-type cells map each alternative to its snapshot shape.
  The compiler, runtime, and script loader use explicit mutable bindings where their algorithms retain
  raw reference values. Source migration and broad regression validation are in progress.

The new suites are `check-pseudo-declarations.py`, `check-macro-zones.py`, and `check-language-runtime.py`; all are
included in quick bootstrap validation. The first two exercise files and scripts. Runtime fixtures cover repeated
registration, delimited multishot effects, 100,000 successive effects, and concurrent protected updates.

Validation on Linux: the two-stage compiler and Nitra builds passed. The quick bootstrap covered
58 flow cases, 209 corner runs, 97 language-server checks, 66 debugger checks, and Theia extension
installation. The Windows installer check reported an optional skip because PowerShell was unavailable.
The run identified two failures: invalid Android executable projects fetched references before rejecting
the project kind, and the Unix installer compiled the new macro zone event hook against the pinned
compiler. Both were fixed and passed their separate target and installer reruns. The quick aggregate
has not been rerun after those fixes. All 153 book examples passed.

Development toolchains rebuild the portable .NET Standard runtime with the host runtime when rebuilding
the runtime sources. If the reference pack is unavailable offline, the build reports the skip and does not
leave a portable runtime copied from the old toolchain.

Additional effect validation covers independently restored exception catchers on repeated resumptions, inherited
callback-row renaming across a compiled interface boundary, and frozen external-call specialization in incremental
graphs. The full incremental compiler matrix produced matching assemblies for unchanged and body-edited builds;
the spliced compiler also rebuilt the runtime correctly. Invalid callable formulas/bindings in otherwise valid
cache records fall back to source compilation. A generated method with 2,000 callback calls compiled and ran.

## Remaining implementation

Historical combined-implementation staging follows. This heading is retained
for existing references; it is not the current remaining-work checklist.
Candidate 91's 35 passing suites supersede the unbuilt/unvalidated statements
below. The current outstanding work is listed near the start of this document.

Constructor-application staging now includes a transactional kind solver wired
to overload rollback, application binding for pseudo constructors, native
constructor witnesses outside user generic classes, and a curried CLR carrier.
The carrier validates its native payload and dispatches through the access
registry. Ordinary value positions reject incomplete constructors. These
changes and their runtime fixtures are unbuilt. Native-value packing/unpacking
has staged conversion and emission paths that preserve ownership identity;
owned carriers forward deterministic cleanup to their native payload.
Access-operation staging now records reads, writes, indexers and ordinary
method calls as complete receiver/argument/result profiles. Stage-two call
substitutions forward these demands across generic functions. A compiler pass
emits ordinary typed native adapters and profile signatures, and exports
positional requirements for DLL consumers. Runtime discovery matches those
signatures, closes generic adapters, and retains a resolved profile; it does not
choose native members or invoke them through reflection. Carrier calls pass
payload storage by reference so adapters can preserve value-type mutations.
Access results must acquire a type from their context or an annotation. The
new source, script and runtime fixtures are staged for combined validation.
Imported kind contracts, recursive-demand normalization, source diagnostics,
CLR masks and the complete separate-compilation path still need validation and
integration before this constitutes finished higher-kind support.
The next acceptance pass must build the combined implementation before expanding
individual edge cases; whitespace checks do not validate compiler semantics.

Combined integration has started. The corrected runtime passes all eight
`check-language-runtime.py` source/packaged gates: generic adapter discovery and
dispatch, the multishot effect runner, ownership transfers/aggregate cleanup,
and synchronization. Evidence is in
`out/facilities-runtime-corrected-checks.log`; that toolchain still uses the
previous compiler, so these results do not establish source lowering or a
successful bootstrap. The new compiler's first diagnostic pass found header,
import, API and internal alias-binding errors across the staged facilities;
the fixes are being built together. `tests/check-language-facilities.py` retains
each selected suite's result against one paired toolchain and continues after
a failing suite so failures across facilities can be reviewed together.

The late-provider discovery gate also passes after an initial lookup miss and
an explicit assembly load (`out/facilities-access-discovery.log`). The first
source higher-kind smoke compile reached generated native adapter code and
exposed a wrapper passing a read-only parameter by reference; that wrapper now
uses a mutable local. The new compiler, macros and CLI have built, while the
portable-runtime stage exposed carrier implementation accesses being treated
as source `F<T>` accesses. Logical applications now carry a compiler-only kind
marker through type cloning; ordinary CLR references to the carrier keep value
kind, and its implementation accesses its own storage directly. These last
fixes are rebuilding and have not passed the source suites yet. Adapter scheme
keys now normalize generic parameter identities and native profiles across DLL
callers. An assembly marker also selects resumable-call lowering for a library
that forwards foreign effects without declaring or performing operations itself;
`check-source-effects-dll.py` covers that transitive path with producer sources
removed.

### Combined candidate 01

The paired compiler/runtime/macros/CLI/scripting build completed in
`out/facilities-combined-build.log`; its immutable test image is
`out/facilities-candidate-01/toolchain`. The combined matrix records results in
`out/facilities-integration-01/results.json`. Runtime, late-provider discovery,
ownership dispatch, immutable policies, local/nonlocal logical cells, effect
formulas and incremental effects pass. Basic constructor applications,
partial applications, arrays, indexed reads/writes, method calls and forwarded
access have passed source and script checks. This is implementation evidence,
not final acceptance: source handlers, policy field initialization, affine
closure generation, inferred subtype getter schemas in scripts and production
callable-effect qualifications still have failures or incomplete validation.

The next build batches the parser, zero-argument adapter array, affine closure
splice and policy field initializer fixes. Partial moves and policy fields
also run as independent matrix suites so an earlier closure failure cannot
hide their results. The synchronization fixture no longer claims ownership of
an ordinary shared nested array; such a claim must be rejected rather than
used to justify omitting its locks.

Candidate 01's matrix has finished: 11 of 20 suites passed, including the full
development callable-effect checker, macro zones and scripting/embedded paths.
Candidate 02 is frozen in `out/facilities-candidate-02/toolchain`. Its policy-field
cleanup/replacement, tuple partial-move checks and higher-kind access/DLL/C#
suites pass. Additional field tests reject repeated partial transfers and
whole-owner transfers after a field move in both source and script. Affine
delegates, including ref delegates, pass; owned closure results need a staged
result-checking correction. Source handler parsing now succeeds, exposing
premature IL emission of queued stage-two bodies. A pending-emission flag now
holds those bodies until global CPS lowering completes; that fix is building.
These results do not yet establish source handler execution or final bootstrap.

1. Introduce constructor kinds/applications in the type system and implement `F<T>`, operation-requirement
   inference, constructor witnesses/carriers, generated adapters, assembly metadata, and assembly-load discovery.
   Ordinary pseudo parameters are not a substitute for this work.
2. Finish final bootstrap validation of generic immutable-copy constraints and shapes. Complete ownership beyond local bindings and named parameter contracts: partial moves, affine escaping closures,
   and nonlocal policy storage. Policies never
   opt out of locks solely because a binding names an affine rule.
3. Finish polymorphic snapshot discovery for runtime subtypes without an emitted companion.
   Concrete/generic inherited data, abstract getters/indexers and dispatch to
   existing compatible subtype schemas have validated implementations above. Complete nonlocal
   logical-cell references, and broaden mutable-source recognition beyond lexical cell names. Finish migration
   and full regression validation of the implemented default-copy bindings.
4. Finish synchronization acceptance against the final paired compiler and bootstrap. Self-build, coroutine
   transitions, ordinary ref/out and value-type receiver identities, delegate calls and proven array guard
   omissions have exercised implementations above. Audit ref-returning multicast delegate address paths and
   their per-target root handoffs separately from ordinary delegate value results. Opaque CLR views do not expose
   their backing storage identity. This is segment protection, not inferred transactions. Segments do not deadlock
   each other: one that may lock several objects takes them together before its first access, or runs alone when they are
   not known there (`lock_planning.n`).
5. Complete explicit higher-order effect types and escaping callable-result contracts. Add handlers/perform
   syntax, ownership-aware multishot checks, and CPS lowering.
   C# exposure requires ordinary library mask functions that resolve effects before the CLR boundary; opaque CLR
   frames are never captured or replayed.
6. Complete editor support, book examples for the remaining facilities, migration, and full acceptance tests.

## Fixed decisions

- Variable policies preserve ordinary CLR types and GC memory management. Deterministic
  cleanup calls resource hooks such as `IDisposable`; it does not manually free managed
  objects or force finalizers. Advanced allocation/free facilities are deferred.
- Eager evaluation remains. Laziness and automatic parallelization are later work.
- Pseudo parameters bind the next declaration; infer their kinds rather than requiring kind annotations.
- Registration is generated by the compiler from ordinary members and supports dynamically loaded assemblies.
- Rules use compiler-understood ownership words, without composition or executable policy bodies.
- `copy` means a deep immutable snapshot; unsupported resource copies fail rather than silently sharing.
- `ref` shares the logical cell, including `Content` checks for type-changing state.
- Effect annotations follow Flix formulas/checking, with optional annotations and inferred summaries.
- Source handlers must preserve direct-style calls, dynamic handler lookup, deep handling, and
  multiple resumptions. A manually constructed runtime computation alone does not complete source
  support. Reference: [Flix effects and handlers](https://doc.flix.dev/effects-and-handlers.html)
  and [its type-and-effect overview](https://doc.flix.dev/effect-system.html).
- Handlers allow multiple resumptions, rejecting duplication of affine/exclusively borrowed captures.
- The user defines atomic-operation intent. Automatic locking protects only scope segments split by calls.
- Commit and push to AZELCALT/Neo-Nemerle after the complete implementation and validation, as subsequently
  authorized by the user. Replacing tracked bootstrap binaries still requires separate authorization.

## Source-82 wider reruns

The full synchronization suite, all 191 executable book examples and all 375
script/parallel/incremental book variants pass on probe 82:
`out/facilities-synchronization82-full-probe.log`,
`out/facilities-book82-probe.log`, and
`out/facilities-book-variants82-probe.log`. Each process exits zero.

The native source and dialect API reruns also exit zero: 52 automatic native
checks in 840 seconds, then 221 dialect checks in 1997 seconds with the configured
2400-second deadline (`out/facilities-native-source73-diagnostic.log` and
`out/facilities-native-dialect73-complete-deadline.log`). The first dialect retry
exceeds 1200 seconds; it is retained as a failed deadline run, not a pass.

File-module execution now gets through the previous async failures, then fails
binding `config.settings` in its async early-access fixture
(`out/facilities-file-modules82-probe-r2.log`). Explicitly marking the declaration
public does not fix lookup (`out/facilities-early82-compile.log`); that speculative
fixture edit is reverted. The lookup failure still needs correction.

Follow-up: this is a stale fixture, not a source lookup regression. `StateVisible`
deliberately requires a module import for qualified source state, and the fixture
also declares that state private. The corrected fixture exports `settings` and
uses reflection for the first property read, preserving the intentional absence
of an import so that the waiting guard is actually exercised. Paired 82 produces
the complete expected seven-line output. A separate importing caller reads and
writes the same state and produces `config sees loaded`, `loaded`, `changed`.
The fixture also checks that a non-importing source caller is still rejected.
The complete file-module rerun remains required.

Incremental unchanged-build IL/message equivalence passes, but the subsequent
body-edit full comparison exceeds its 1200-second compile deadline. It is not a
completed incremental gate. The compiler-build deadline is now configurable
(`--compile-timeout`, default 3600 seconds); remaining body-edit, spliced-compiler
and declaration-edit assertions remain enabled and still require validation.

Full snapshot 83 is frozen in `out/facilities-bootstrap-source-83/` (5641 inputs,
with `out/facilities83-bootstrap-sources.json`) and its self-bootstrap is active.
Its executable core matches paired 82; the sole core-input difference is a
verified documentation-only macro comment. The snapshot predates the later
incremental deadline adjustment. No tracked boot binaries are replaced.

## Private shared-result origins (source 84, under validation)

Paired 82 rejects a checked shared-result method returning a private owned field:
`out/facilities-borrowed83-audit/baseline.log`. The return cannot acquire its
field-origin contract, so both declaration checking and the caller reject it.
Source 84 allows nonpublic owned-field paths specifically for shared results.
Those paths are analysis recipes: the method supplies the actual returned value,
and shared bindings never replace it with a caller-side private-field access.
Exclusive results retain the public-path requirement because rebinding currently
emits a storage writeback. Source/script fixtures cover shared reads, rejected
mutation and an overlapping exclusive owner loan. A source-removed DLL fixture
also checks that the field stays inaccessible. These checks are staged, not yet
passing evidence. The 533-input build is frozen in `out/facilities-source-84/`,
with hashes in `out/facilities84-input-sources.json`.

The corrected complete file-module run is
`out/facilities-file-modules82-corrected.log`. A fresh complete incremental run,
including body/declaration edits and spliced-compiler execution, is
`out/facilities-incremental82-full.log`. Both are still running at this checkpoint.

## Completed source-82 gates and source-85 follow-up

The corrected file-module suite exits zero
(`out/facilities-file-modules82-corrected.log`). The complete incremental suite
also exits zero (`out/facilities-incremental82-full.log`): unchanged and body-edit
builds each reuse 120 of 143 inputs while preserving normalized IL and diagnostics;
the spliced compiler produces the same runtime; a declaration edit recompiles
everything. This validates the configurable deadline and conservative reuse
assertions rather than only the earlier warm-build result.

The 35-suite source-82 facilities run completes with 34 passes. Its sole failure
is the 120-second deadline while compiling the source effect-runtime fixture,
not an assertion failure (`out/facilities-acceptance82/runtime.log`). A full runtime
rerun uses the configurable 300-second compilation deadline; all execution
assertions retain their 30-second deadline. Its result is still pending.

Full bootstrap 83 builds both compiler stages, all Nitra stages, the portable
runtime, scripting and LSP, then fails downloading pinned editor dependencies
inside the sandbox. The separately approved package retry succeeds at
`out/facilities-editor83-retry/nemerle-0.2.0.vsix`. This does not claim that the
bootstrap's subsequent test phase ran or passed.

Source 84 builds and passes all eight private-field source/script outcomes,
including rejection of an overlapping owner loan and private exclusive writeback.
Its source-removed DLL consumer fails because normal imported member lookup
deliberately excludes private fields. Source 85 adds a separate ownership-origin
descriptor lookup on imported types, without populating ordinary member lookup.
It is frozen in `out/facilities-source-85/` with the 533 hashes in
`out/facilities85-input-sources.json`; its build and DLL acceptance are pending.

The runtime rerun completes all eight source/packaged checks and exits zero
(`out/facilities-runtime82-complete-deadline.log`), completing the sole failed
source-82 facilities gate. The approved editor-package check also exits zero:
`out/facilities-editor83-package-check-unsandboxed.log` verifies bundled content
and actual server initialization. Its first sandboxed attempt fails because
Node's `spawnSync("dotnet")` is denied with EPERM, not because .NET is missing.

Source 85 fails to build because the new match uses `ExternalTypeInfo` without
its enclosing `LibraryReference` type. The corrected fully qualified name is
frozen in source 86 (`out/facilities86-input-sources.json`); validation is pending.

Source 86 subsequently completes its compiler/macros/CLI/scripting build.
`out/facilities-private-shared86-targeted.log` exits zero with all eight
source/script outcomes and all source-removed DLL checks: a shared read succeeds,
mutation and an overlapping exclusive owner loan fail, and direct field access
remains rejected. Candidate 86 is frozen with 211 artifact hashes in
`out/facilities-candidate-86/artifacts.json`. The book now distinguishes supported
private shared origins from unfinished private exclusive writeback.

The subsequent complete borrowed-projections suite also exits zero on candidate
86, along with type-flow, runtime and access-discovery, in
`out/facilities-acceptance86/results.json`. The remaining facilities suites are
running from full frozen snapshot 87 (5641 inputs,
`out/facilities87-bootstrap-sources.json`). All 533 core hashes match candidate
86. Its separate complete self-bootstrap is active in
`out/facilities-self-bootstrap-87/`; no tracked bootstrap files are replaced.

## Private exclusive storage (source 88, staged)

Private exclusive projections require a real storage address for rebinding and
native ref/out operands. Source 88 stages backend-generated typed get/set/ref
entries inside the declaring type, plus a saved-IL rewrite of checked private
field accesses to those entries. Fields stay private. Imported source lookup
hides the generated entries; imported ownership contracts verify their generated
marker, receiver, argument and result signatures before trusting the storage.
Shared contracts continue to work with older producers that lack these entries.

The complete platform checks pass on Mono and CoreCLR in
`out/facilities-ownership-storage-platform88-r3.log`. The new runtime checks cover
class and struct receivers, generic payloads, generic separate assemblies,
private storage identity, all three get/set/address operations and reuse of
validated existing entries. An earlier run exposes and fixes a generic member
reference signature mismatch; its failing log is retained.

Compiler wiring and source/script/source-removed DLL cases are staged together
for private payload mutation, whole-cell replacement and a scalar loan passed
by managed reference to Interlocked. These language checks are not yet passing
evidence. The development build uses 534 frozen inputs (including the new
platform source) in `out/facilities-source-88/`, with hashes in
`out/facilities88-input-sources.json`. Source-87 acceptance remains tied to its
older immutable inputs and cannot validate this extension.

A follow-up uses full assembly identities for external storage registrations,
so different versions with the same simple name cannot share a slot recipe.
`out/facilities-ownership-storage-platform89-negative.log` exits zero on Mono and
CoreCLR, covering version isolation, rejection of readonly storage addresses and
rejection of tampered reused accessors as well as the earlier runtime cases.
The source-88 frozen build predates this identity refinement. Compiler wiring
and end-to-end language validation remain pending.

Source 88 exits with compiler-source errors: the library member filter uses an
unimported `continue` macro, and the new reflection checks need explicit nullable
receiver narrowing. Source 89 replaces the former with an ordinary predicate
and checks/narrows declaring types and methods before accessing them. It also
contains the full-assembly-identity refinement. Its 534 inputs are frozen in
`out/facilities-source-89/` with `out/facilities89-input-sources.json`; the
development build is active. The staged language checks now include generic
private owners in both source and source-removed DLL consumers.

Volatile storage also needs backend handling: an existing `volatile.` prefix
cannot remain before a replacement call. Accessors now perform volatile reads
and writes internally, while the managed-address accessor omits the invalid
`volatile.ldflda` prefix. The first CoreCLR check rejects that prefix even though
Mono accepts it. The corrected complete platform checks exit zero on both
runtimes in `out/facilities-ownership-storage-platform90-volatile-r2.log`;
the initial failure is retained. Source/script cases for volatile rebinding and
native address use are staged. This backend-only change preserves the public
platform API; source 89's frozen build still uses its earlier backend body.

Source 89 completes the development build and is frozen in
`out/facilities-candidate-89/`. Its first private-exclusive source case fails at
assembly saving: `ExportStorage` asks for a TypeBuilder that finalization has
already released (`out/facilities-private-exclusive89-targeted.log`). Source 91
uses the retained field emission handle's declaring type instead, preserving the
CLR name and generic arity without extending the compiler builder's lifetime.
It also includes the tested volatile backend. The 534-input snapshot and active
development build are recorded in `out/facilities91-input-sources.json` and
`out/facilities-integration-build-91.log`. No private-exclusive language pass is
claimed yet. Source 90 is a backend-only probe with the source-89 compiler, not
an end-to-end correction of the save-time failure.

Source 91 completes its development build and is frozen in
`out/facilities-candidate-91/` with 211 artifact hashes and its 534 source hashes.
Private payload mutation and rebinding pass as source and scripts in
`out/facilities-private-exclusive91-targeted.log`. That run then rejects the
fixture's direct use of a borrowed scalar read in Console.WriteLine; the fixture
now gives that read an explicit shared destination rather than changing the
compiler's borrowing rule. The subsequent complete remaining target run exits
zero (`out/facilities-private-exclusive91-targeted-r2.log`), including native
managed addresses, generic owners and volatile storage.

The source-removed DLL checks also exit zero after expansion to volatile fields
(`out/facilities-private-exclusive91-volatile-dll.log`): ordinary/generic/volatile
private rebinding and scalar managed-reference calls execute correctly; an
overlapping loan and direct calls of generated storage entries remain rejected.
All three current language-facilities chapter examples compile and print their
documented output (`out/facilities-private91-book.log`). The full borrowed-origin
suite and chapter script/parallel/incremental variants are running; final
current-source bootstrap and wider acceptance remain required.

The complete source-91 borrowed-projections suite now exits zero
(`out/facilities-borrowed91-complete.log`). It retains all earlier indexed
selection, alias, exception-unwind, readonly/overlap, return-origin and
source-removed DLL assertions alongside the new private cases. The expanded
volatile DLL run is separate passing evidence, as that expansion followed this
full run's start. The updated chapter's nine script/parallel/incremental runs
also exit zero (`out/facilities-private91-book-variants.log`).

## Checked property origins (source 93, staged)

Candidate 91 rejects a checked borrowed-result function whose body reads
`box.Items`, even when that getter only returns an owned field
(`out/facilities-property93-audit/baseline.log`). Source 93 stages a getter-origin
contract derived only from a closed, parameterless getter whose entire typed
body is an owned-field path. The call still executes normally. Side effects,
open virtual dispatch and arbitrary getter computations do not receive this
proof. The metadata is compiler-derived and transports field origins through
DLLs without exposing fields or changing the CLR signature.

Checker integration preserves readonly source permissions, checks the selected
field path rather than all sibling storage, and captures indexed receivers once.
Unqualified escapes remain rejected, while immutable snapshots keep their normal
copy behavior. Source/script cases and source-removed DLL consumers are staged
together, including producers that never call their own getters from a borrowed
wrapper. None of these new cases is yet passing evidence.

The runtime marker, compiler and tests are under validation using 534 frozen
core inputs in `out/facilities-source-93/`, with hashes in
`out/facilities93-input-sources.json`. The development build is active in
`out/facilities-integration-build-93.log`. Full bootstrap 92 is separately live
from the previous committed 5643-input snapshot; it cannot validate this new
property-origin extension.

A source review identifies an additional origin requirement: an inherited
getter must resolve its path through its declaring type, not a derived receiver
that might hide a field with the same name. The worktree now qualifies that
receiver explicitly, and excludes type-changing casts from the simple getter
proof. Two staged cases cover inherited hidden-field separation and rejection
of cast-dependent getter paths. The ordinary inherited fixture independently
compiles and prints 42 on candidate 91
(`out/facilities-property93-audit/inherited/syntax.log`); its checked getter loan
still requires the new compiler. These corrections postdate frozen source 93
and are not validated by its ongoing build.

Source 93 subsequently exits with an optional-list snapshot error at the local
captured by the getter metadata callback. That local now uses an ordinary
reference binding; it does not change `def` behavior. Source 94 freezes that
correction together with the inherited-receiver and cast-path checks in
`out/facilities94-input-sources.json` (534 core inputs). Its development build
is active in `out/facilities-integration-build-94.log`, reusing the successfully
built new runtime from the cache. Property-origin execution remains unverified.

Source 94 subsequently builds runtime/compiler/macros/CLI/scripting successfully.
Its first inherited-getter and basic shared-getter execution cases fail: getter
origin inference rejects the method return block retained by T2. The typed-tree
dump in `out/facilities-getters94-tree.log` shows that block enclosing only
`this.Data`; T3 removes it later. Source 95 unwraps that block while retaining
the strict field-path matcher, which still rejects jumps, calls and side effects.
Its 534 frozen inputs are recorded in `out/facilities95-input-sources.json`.
The build is running in `out/facilities-integration-build-95.log`; this correction
has not yet passed execution validation.

A subsequent source review also corrects the forced-typing path: the getter
inference recursion guard must be released while its body typer runs, so the
completion callback can cache the proof before T3 rewrites the body. The caller
then consumes that cached proof rather than inspecting the post-lowering body.
This follows the existing borrowed-result inference protocol. A forward-wrapper
test is staged with the other getter cases. This correction postdates frozen
source 95 and still needs its own build and execution validation.

Source 96 freezes the forced-typing correction in 534 core inputs
(`out/facilities96-input-sources.json`), with the complete borrowed-projection
test separately frozen and hashed in `out/facilities96-test-sources.json`.
Its development build is active in `out/facilities-integration-build-96.log`.
Meanwhile all four rejection fixtures (cast-dependent path, side effects,
open virtual dispatch and forged metadata) pass as both source and scripts on
candidate 94 (`out/facilities-getters94-negative-fixtures.log`). Those eight
checks establish fixture validity, not successful getter-origin inference.

After source 95's compiler stage completes, an isolated diagnostic image combines
that compiler with candidate 94 support (`out/facilities-getter95-preflight/`).
Both inherited and basic shared getter cases still fail in
`out/facilities-getter95-preflight.log` and
`out/facilities-getter95-preflight-basic.log`. This is not paired acceptance;
it shows that unwrapping the return block alone does not resolve inference.
The source-96 forced-typing correction and complete paired checks remain needed.

Source 95's complete paired build subsequently succeeds, but its targeted
getter run fails the inherited case (`out/facilities-getters95-targeted.log`).
Source 96's compiler stage also builds; its isolated diagnostic inherited case
still fails. A diagnostic-only IL-instrumented copy of that compiler records
the actual receiver shape in `out/facilities-getter96-trace/run.log`:
`_N_closurised_this_ptr.Data`. T2 has replaced the `This` node with a local of
the distinguished `ClosurisedThisPointer` kind. The matcher did not accept
that root, although the existing snapshot getter checker already does.
Source 97 accepts exactly that local kind as `this`; ordinary local aliases
remain outside the field-path proof. Its 534 core inputs and the complete test
are frozen in `out/facilities97-input-sources.json` and
`out/facilities97-test-sources.json`. The build is active in
`out/facilities-integration-build-97.log`, based on paired candidate 95.
The instrumented image is only a diagnostic artifact, not acceptance evidence
or a replacement for any tracked binary. Getter execution remains unverified.

The borrowed-projection runner now collects independent source, script and DLL
failures rather than stopping at the first assertion. Original semantic
assertions and timeouts are retained; any collected failure still makes the
suite exit nonzero. A mixed run on paired candidate 95 records the known basic
getter failure twice, then passes both side-effect rejection variants and both
private shared-field variants (`out/facilities-borrowed-harness-collection.log`).
The updated runner is separately frozen in
`out/facilities-getters97-expanded-tests/inputs.json`; the test snapshot already
queued with source 97 remains unchanged.

Paired candidate 96 completes its build and fails the first inherited case in
the original frozen suite (`out/facilities-borrowed96-complete.log`). Running
all getter cases with the collecting runner produces 31 reported outcomes:
10 pass and 21 fail (`out/facilities-getters96-collected-baseline.log`). The
failures include both source/script variants of origin-dependent operations
and the source-removed DLL consumer; these are outcomes sharing the missing
receiver proof, not 21 independently established compiler defects. Snapshot
copies and the four strict rejection scenarios pass. The DLL producer's second
build actually reuses its one file (`getter-build-2.log` in the printed artifact
directory). The CLR incremental backend preserves derived method attributes
via `AddReusedAttributes`; the new getter metadata still needs execution proof
after a successful initial inference.

Source 97's compiler stage builds. Its isolated diagnostic image passes all 30
source/script getter checks (`out/facilities-getter97-preflight.log`), including
inheritance, forward typing, exclusive writeback, sibling loans, selected-once
indices, snapshots and strict rejections. Its DLL consumer fails. Inspection
of the reused producer DLL confirms that both getter-origin attributes survive
incremental reuse; the imported-reader comparison omitted the nested-type-name
normalization already used by the other ownership metadata readers. Nemerle
emits the attribute under `Nemerle.Internal+BorrowedGetterProjectionAttribute`.
Source 98 normalizes `+` to `.` before matching, and freezes the collecting
runner with its 534 core inputs in `out/facilities98-input-sources.json` and
`out/facilities98-test-sources.json`. Its paired development build is running
in `out/facilities-integration-build-98.log`. A separate diagnostic constant
comparison patch checks that interpretation without modifying frozen inputs
or any tracked binary; it does not replace source-built validation.

The diagnostic metadata-comparison image passes the complete source-removed
getter DLL scenario (`out/facilities-getter98-metadata-preflight.log`), including
the unchanged incremental producer and all six positive/negative consumers.
Source 98 still needs its own paired execution proof. A full 5643-input snapshot
of source 98 is also running the complete bootstrap in
`out/facilities-self-bootstrap-98.log`; its 534 core hashes match the development
build inputs exactly (`out/facilities98-bootstrap-sources.json`). The book now
includes a complete simple-getter borrow example and explicitly marks this
support as under development. That documentation update postdates the full
bootstrap snapshot and will be checked separately against the final toolchain.
