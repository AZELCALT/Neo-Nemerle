# Language facilities: intended behavior and implementation status

This chapter describes the language-facilities development checkpoint. Some
facilities have passed their integration suites; others still need corrections
or final acceptance. A successful compiler build does not establish that every
feature below is ready for production. Existing bootstrap binaries are not
replaced by this source checkpoint.

## Intended behavior

Ownership policies attach to bindings, using `decl value[Policy]:Type`.
Standalone policies describe owned, shared, exclusive or immutable access;
policy composition is deferred. Owned bindings transfer rather than duplicate
resources. Cleanup invokes hooks such as `IDisposable` on scope exit, including
exception paths. This works with CLR garbage collection: disposing a resource
does not manually free its managed object. Partial transfers track the remaining
fields or tuple components. Escaping closures that capture owned values must
themselves have an ownership-qualified destination or result.

`copy` produces a deep immutable snapshot, preserving supported graph sharing
and cycles. It must reject unsupported resources rather than silently retain
mutable references. `ref` shares a logical cell; changing a cell's content is
observable through its references. Generic constraints and runtime subtype
schemas must preserve these rules across library boundaries.

Default synchronization protects scope segments that access shared mutable
storage. Calls and coroutine transitions create boundaries between segments.
Proven exclusive storage can avoid unnecessary guards. These guards do not
infer an application's transactions, guarantee deadlock freedom, or make a
sequence of separate segments atomic; explicit atomic intent remains the
programmer's responsibility.

Effect annotations use formulas such as `\ effect{}`, `\ effect{IO + State}`
and named effect masks. Unannotated functions retain inference. Callable
qualifications must survive assignment, generic storage, returns and separate
compilation. Ordinary eager evaluation remains; laziness is later work.

The intended algebraic-operation syntax is `effect Ask { def ask():int; }`,
`perform Ask.ask()`, and `handle { ... } with { Ask.ask(resume) => ... }`.
Handlers are intended to support deep handling and multiple resumptions through
compiler-lowered source calls. Affine or exclusively borrowed values cannot be
duplicated by a multishot continuation. Arbitrary CLR frames cannot be captured;
libraries expose ordinary C#-callable wrappers that resolve effects before
crossing that boundary. The ordinary source handler paths below have passed;
the complete extension still needs final acceptance and boundary work.

For example, this handler resumes the suspended computation twice:

```nemerle
effect Ask { def ask():int; }

Answer():int \ effect{}
{
  handle { perform Ask.ask() + 1 }
  with { Ask.ask(resume) => resume(1) + resume(2) }
}

System.Console.WriteLine(Answer()); // 5
```

```text
5
```

Each `resume` runs the continuation through the remainder of the handled body.
A clause may also return without resuming. In a library, expose a public
function that handles its effects and returns an ordinary CLR result; C# calls
that wrapper. Direct calls to unresolved effectful methods require a Nemerle
effect-aware caller and are rejected by C#.

Pseudo declarations such as `pseudo F,T;` introduce names whose kinds are
inferred. `F[T]` represents application of a type constructor. The compiler
derives access requirements from ordinary member/indexer/method use and emits
typed adapters and registration metadata. Runtime lookup selects a registered
scheme, including schemes in dynamically loaded libraries. This does not add
native higher kinds to CLR generics. C# callers use ordinary wrappers with
native CLR signatures.

Macro zones, delimited by `<{ ... }>`, give visible providers a dedicated region
for context-sensitive syntax and aggressive expansion. A provider must be in
scope through normal visibility and file resolution. Its syntax does not become
global merely because its assembly exists.

## What has been checked

These results come from paired development toolchains built from this work.
Each row describes completed checks, not blanket approval of the entire feature.

| Facility | Completed integration checks |
| --- | --- |
| Ownership | General ownership and full contract suites; all 96 resource checks, including partial tuple/field moves, field initialization/replacement, affine delegates, owned closure/tuple returns, exceptions, async and iterators; DLL and C# wrapper boundaries. |
| Copy and reference | Full snapshot, immutable-policy and local/nonlocal logical-cell suites, including inherited/generic layouts, projected getters in scripts, cycles, sharing and C# read-only boundaries. |
| Synchronization | Full source/script suite, repeated parallel compilation, CLR ref-return evaluation order, coordination across DLLs, and C# runtime-only deployment. |
| Callable effects | Complete checker suite under the former development switch; default-mode source checks and qualified-library rechecks, including C# and incremental contracts. The wider default-mode matrix is running. |
| Source handlers | Source/script checks for deep and multishot handling, arguments, nested handlers, abort, catch/finally, loops and pattern matching; deep calls through two DLLs with producer sources removed; C# wrapper execution with runtime-only deployment and rejection of direct unresolved calls. |
| Combined facilities | Source/script execution of snapshot handlers, multishot snapshot handlers and higher-kind access inside handlers. Generated helper methods are lowered before CLR finalization. |
| Higher-kind access | Constructor/partial applications, arrays, reads/writes, properties, method calls, forwarding and polymorphic use in source/scripts; separate DLLs, late-provider discovery and C# wrappers. |
| Macro zones | Full zone/provider suite, incremental expansion checks, and saved execution without compiler or macro tooling. |
| Scripting | Core scripting/embedded integration suite, including source execution, compiled artifacts and runtime-only artifact evaluation. |

## What remains unfinished

- **Latest source checkpoint:** field-policy validation now also runs for unused
  fields. Kind-boundary work adds native generic-parameter checks, prefers exact
  generic arity during lookup, and carries inferred kind constraints between
  compilation stages. New `field-boundaries` and `kind-boundaries` suites cover
  these changes, but this batch has not passed acceptance. The generic-kind
  helper's missing type qualification is fixed. Rebuild r4 completed the compiler,
  macros, CLI and portable runtime, then failed in scripting because imported
  kinds were inspected before the core environment existed. An initialization
  guard is staged. Follow-up builds found and corrected a catch-pattern syntax
  error and a nullable reflection access in the new metadata reader. Rebuild r7
  includes those fixes and the snapshot-discovery change below; acceptance is
  still pending. Previously passing toolchains do not validate these latest
  source changes.
- **Generic owned results:** an owned aggregate cannot capture an ordinary,
  unconstrained generic argument: it could alias a borrowed mutable object.
  The dispatch examples now transfer `decl item[Owner]:T` instead. The complete
  source/script/DLL/C# dispatch suite passes with this contract, including a
  negative test for the unqualified argument
  (`out/facilities-dispatch-transfer-full.log`). This validates the ownership
  behavior in candidate 08, rather than the newer kind/field source batch.
  A resource-valued variant also exposed missing owned-array element cleanup.
  Compiler cleanup selection and runtime traversal are now staged to fix that
  gap. The runtime source passes explicit cycle/alias checks and cleanup of
  20,000 elements after a child throws; the packaged compiler/script path still
  needs its rebuild and execution check.
- **Source handler boundaries:** escaping resumptions and resumable local
  functions need effect-qualified escape contracts. Resumable construction and
  ref/out signatures need an explicit storage/construction boundary. Virtual,
  async/iterator and broader generic dispatch need additional implementation or
  validation; ordinary CLR ref/out interoperability is separately supported.
- **Snapshot cache coverage:** the getter proof fix passes the full snapshot
  suite. The cached-factory regression now passes by retyping the requesting
  file while unrelated files may reuse IL. Persisting/replaying snapshot demands
  would recover that reuse; broaden imported-base and subtype-demand coverage.
  A new separate-library probe confirms the missing local-subtype companion
  when only the imported library performs the copy. Discovery from the imported
  base's authenticated companion is staged, with rebuilt execution still pending.
- **Kind and field boundaries:** broaden checks of imported/inferred kinds,
  recursive access requirements, and policy-bearing fields across library and
  CLR boundaries. Passing the ordinary access examples is not a proof of all
  constructor-kind combinations or access policies.
  Exact kind-signature metadata and separate-library arity checks are now staged
  for the next build; they are not yet validated. The existing CLR feature
  marker alone does not describe the exact inferred constructor kind.
- **Final acceptance:** finish the complete default-mode effect suite and combined
  regressions against the final image, then self-bootstrap, validate editor/LSP
  packaging and compile the book examples. No final self-bootstrap or complete
  editor acceptance is claimed for this checkpoint.

Follow-up commits will update this chapter as these items are completed. The
engineering record in `doc/LANGUAGE-FACILITIES.md` retains intermediate results
and artifact locations for reproducing individual checks.
