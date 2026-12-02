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

A checked library function can return a borrow of an owned field. The
`BorrowedResult(0)` contract ties the result to the first parameter; the compiler
checks the returned field's origin and keeps that storage borrowed at the caller.
This example requires the field-origin development checkpoint (62 or later):

```nemerle
using Nemerle.Imperative;
rule OwnBag { owned; }
rule ReadBag { shared; }
sealed class Bag {
  public decl Values[OwnBag]:array[int] = array[42];
}

[Nemerle.Internal.BorrowedResult(0)]
BorrowValues(decl bag[ReadBag]:Bag):array[int] { bag.Values }

Run():void {
  decl bag[OwnBag]:Bag = Bag();
  {
    decl view[ReadBag]:array[int] = BorrowValues(bag);
    System.Console.WriteLine(view[0]);
  }
  bag.Values[0] = 43;
}
Run();
```

```text
42
```

The view is read-only. Its scope ends before the owner writes the field again.
Exclusive borrowed results use an exclusive parameter and destination instead.
Direct public owned-field paths have source, script and DLL checks; broader
origin combinations and escaping borrowed holders remain development work.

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

See [Effects and handlers](15-effects.md) for callable contracts, effect masks,
operation declarations, multishot examples and C# wrappers. The
[macro chapter](09-macros.md#macro-zones) explains how a zone owns its input and
builds its local AST without a separate grammar declaration.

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
| Ownership | Earlier toolchains pass general ownership, contract and resource suites, including partial moves, fields, affine delegates, closure returns, exceptions, async and iterators. Candidate 51 passes the complete field-access suite; its resource rerun exposes a closure-storage regression whose correction is building. Earlier passes do not establish current-image acceptance. |
| Copy and reference | Full snapshot, immutable-policy and local/nonlocal logical-cell suites, including inherited/generic layouts, projected getters in scripts, cycles, sharing and C# read-only boundaries. |
| Synchronization | Full source/script suite, repeated parallel compilation, CLR ref-return evaluation order, coordination across DLLs, and C# runtime-only deployment. |
| Callable effects | Complete default-mode callable qualification, effects, formula and incremental suites on candidate 08, including library/C# contracts. Final-image rechecks remain pending. |
| Source handlers | Source/script checks for deep and multishot handling, arguments, nested handlers, abort, catch/finally, loops and pattern matching; deep calls through two DLLs with producer sources removed; C# wrapper execution with runtime-only deployment and rejection of direct unresolved calls. Virtual/interface/abstract dispatch, pure implementations, generic signatures, DLLs and separately compiled implementations pass on candidate 46. |
| Combined facilities | Source/script execution of snapshot handlers, multishot snapshot handlers and higher-kind access inside handlers. Generated helper methods are lowered before CLR finalization. |
| Higher-kind access | Constructor/partial applications, arrays, reads/writes, properties, method calls, forwarding and polymorphic use in source/scripts; separate DLLs, late-provider discovery and C# wrappers. Candidate 51 passes the full pseudo and kind-boundary suites, plus incremental access-body/profile changes and source-removed DLL execution. |
| Macro zones | Full zone/provider suite, incremental expansion checks, and saved execution without compiler or macro tooling. |
| Scripting | Core scripting/embedded integration suite, including source execution, compiled artifacts and runtime-only artifact evaluation; all eleven async/binding parity programs pass on candidate 39. |
| Module initialization | Plain annotated mutable bindings execute their initializers in statement order, including dependent source/script bindings and shadowed logical-cell references. |

## What remains unfinished

The current checkpoint builds paired compilers 54 and 55. Compiler 55 passes
nine targeted owned-closure cases, six native-address cases and late-diagnostic
checks in source/scripts; broader resource/callable/effect reruns remain pending.
Compiler 51 passes the complete immutable-policy, snapshot and snapshot-cache
suites, and the general ownership, ownership-dispatch and field-boundary suites.
Its composition suite exposes a generated higher-kind effect entry incorrectly
declared as a new virtual member of a sealed class. Both self-hosted compiler
stages pass; the complete bootstrap stops in Nitra grammar with legacy reference
bindings triggering unwanted snapshots and secondary contract errors. Explicit
reference-binding migration is under validation. These failures remain open in
this checkpoint.

- **Higher-kind integration:** candidate 51 passes the complete pseudo and
  kind-boundary suites, including recursive native/abstract constructors,
  conversions, boxing, DLL consumers and C# wrappers. Incremental checks also
  verify changed access behavior, rejection of incompatible access profiles,
  recovery and DLL-only consumption. These checks prove correctness for those
  cases; they do not promise IL reuse for every generated scheme. Final compiler
  and bootstrap acceptance is still pending.
- **Field borrow lifetimes:** scoped shared/exclusive field loans, overlap
  protection, replacement cleanup, constructor freshness and DLL consumers pass.
  The full ownership-contract rerun passes on candidate 51, including DLL and
  ordinary C# mask consumers. Compiler 51 also
  passes nine indexed-loan source/script cases: selected-slot writeback, indices
  evaluated once, disjoint/overlapping paths, nested arrays, publication rejection
  and replacement cleanup. Shared/exclusive field-slot origins and loans stored
  in escaping objects still need lifetime contracts; the complete paired-51
  ownership regression run is pending.
- **Source handler boundaries:** candidate 39 executes saved multishot
  resumptions, invocation under a caller's outer handler and forwarding through
  a named helper in both source and scripts. Its callable suite passes returned
  and generic closures, independent instance receivers, DLL consumers without
  producer source, and C# handler masks. Candidate 46 passes all three dispatch
  transports: source, DLLs without producer source, and implementations compiled
  separately from their contract DLLs. Coverage includes virtual/interface/abstract
  calls, generic methods/base classes, multilevel overrides and pure implementations.
  Resumable construction and ref/out signatures need explicit storage and
  construction boundaries. Async/iterator and broader generic dispatch
  need additional implementation or validation; ordinary CLR ref/out
  interoperability is separately supported.
- **Snapshot cache coverage:** the getter proof fix passes the full snapshot
  suite. The cached-factory regression now passes by retyping the requesting
  file while unrelated files may reuse IL. Persisting/replaying snapshot demands
  would recover that reuse. Candidate 09 also passes discovery of a caller's
  local derived companion when only the imported library performs the copy,
  with producer sources removed. Broader subtype combinations still need coverage.
- **Final acceptance:** rerun the complete default-mode effect qualifications and combined
  regressions against the final image, then self-bootstrap, validate editor/LSP
  packaging and compile the book examples. No final self-bootstrap or complete
  editor acceptance is claimed for this checkpoint.

Candidate 09 is a complete development build of runtime, compiler, macros, CLI
and scripting. Its generic owned-resource return passes in source and scripts:
`decl item[Owner]:T` transfers into the returned owned array and its elements
are disposed on scope exit. An ordinary unconstrained `item:T` is rejected
because it could alias borrowed mutable data. Runtime checks also cover cycles,
distinct resources that compare equal, and cleanup of 20,000 elements after a
child throws. The full dispatch suite passed on candidate 08 before this
resource-valued case was added; final-image regression acceptance remains open.
Candidate 10 also completes a source self-build of compiler, macros, CLI,
runtime and scripting. The isolated candidate 09 scripting acceptance passes
embedded APIs, source/artifact/runtime-only execution, REPL behavior and eleven
async/file parity programs. This does not replace final bootstrap acceptance.

Follow-up commits will update this chapter as these items are completed. The
engineering record in `doc/LANGUAGE-FACILITIES.md` retains intermediate results
and artifact locations for reproducing individual checks.
