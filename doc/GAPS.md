# Known gaps

Open edges of the current design, each with what happens today. None of them lets an invalid program through silently
unless it says so. These edges will be closed, which can change what happens there: do not rely on them (see
[HOW-IT-IS-BUILT.md](HOW-IT-IS-BUILT.md#what-is-supported)).

## Scopes and spaces

- **A slot's type is one .NET type.** A plugin compiled against the binary that declares the scope uses that binary's
  types (chapter 11, scripts as plugins). Two binaries compiled apart, each with its own copy of a type, cannot share
  a value of it: .NET makes an object of one copy, and Nemerle does not convert it (a copy would be another value).
  Reading or writing the slot with the other copy is an error that says so; a slot of no fixed type (a `Content`)
  takes either.

## C# interop

What a C# library's metadata says beyond its members' types is read (a nullable `string?`, `init`, `required`), and
`with`, Deconstruct, `in` and `ref`-returns call into C# (chapter 12). The rest is **not yet**, not refused — none of
it violates the type system, the same way generic types were "not here yet" before they were added:

- **`params Span<T>`/`ReadOnlySpan<T>`.** Calling with a prebuilt span or array works (`F(a)`, and with other
  parameters before it); the C# 13 loose-literal sugar (`F(1, 2, 3)`) is intentionally not provided — pass an array.
- **Nemerle's own shapes as C# sees them** (the reverse direction). A Nemerle function value crosses as a
  `Nemerle.Builtins.Function` (an `apply` method, not a delegate) and a several-type value as a `Nemerle.Scopes.Content`
  — both now reachable from C# through helpers rather than native shapes: `Nemerle.Interop.AsFunc`/`AsAction` wrap a
  function into a `Func`/`Action`, and `Content` carries `Read[T]()`/`As[T]()`. The output carries no nullable (`?`)
  annotations, and that is correct, not a gap: nullability is not a Nemerle type-system notion. A `string` is a
  `string`, never `{string, null}`; the only union is a `Content` (several-type), and the `{T, null}` set exists only
  when *reading* a C# `string?` (a CLR-API concept Nemerle imports, chapter 12). So there is nothing to annotate —
  emitting "nullable" would misstate Nemerle's model, and emitting "non-null" would be unsafe (a value may still be
  null at the CLR level). Oblivious is the honest emission; "nullable" is a read-side concern only, already handled.

## Extensions

- **A Nitra grammar's code still reaches an extension through a plain `.`.** Code in a `.nitra` file is compiled by
  the boot toolchain's Nitra, whose parser predates the extension-dot mark, so `.:` there would read as `.`. Until
  boot carries the mark, a member written in a `.nitra` file keeps the old rule (a member, else an extension), like
  code a macro writes. With boot refreshed past this, `.nitra` code moves to `.:` and the exception goes.

## Targets

- **Android and Apple targets build libraries, not apps.** The app (APK, IPA) is packaged and compiled ahead of time
  by the platform's .NET workload; a Nemerle library goes into such an app project. Platform outputs are compiled
  here but not run (no device or Windows in `./bootstrap`).
- **Platform reference assemblies are read through stand-in copies.** The runtime does not load reference
  assemblies, so the compiler reads a cached copy without the reference marks (`/tmp/nemerle-reference-copies`).
  The attributes the compiler reads (`Obsolete`, `DefaultMember`, `Conditional`, `InternalsVisibleTo`) are the
  core library's and come through whole; an attribute type defined inside such a copy returns defaults if the
  compiler ever constructs one.
- **Targets not reached:** .NET Framework before 4.6.2 (the .NET Standard 2.0 `Nemerle.dll` needs 4.6.1+),
  .NET Standard 1.x, UWP and older dead platforms, and any .NET newer than the one the compiler runs on.
- **Older .NET is checked by its reference assemblies, not run** in `./bootstrap` unless that runtime is installed
  (Mono runs the `net48` checks).

## Hiding members

- **Hiding stops at the access boundary and the name.** `private`, `hidden` and the folder-module rules are
  compile-time boundaries (chapter 7); a hidden member is still emitted as a CLR-private metadata row, so reflection
  in the same process can enumerate and invoke it. The CLR has no flag that hides a live, callable method from
  reflection — every metadata row is visible, and `SuppressIldasmAttribute` is a no-op on modern .NET. Past the
  boundary the only lever is obfuscating the name. The member itself is as stable as any other; what is **unstable
  is reaching for an already-private member by name** — a reflection lookup of a hidden member breaks as its
  obfuscated name changes. That is intended: depending on a private reference that way already means reverse
  engineering. Making a member genuinely unreachable through metadata (rather than only un-named) is still open and
  needs discussion before it is settled.

## Tooling

- **Renaming a type checks the workspace** (members and locals are renamed from the symbol index), and the names
  it edits are those its files' identifiers mean: a name in a string or a comment is left as it is.
- **`-incremental` reuses whole files, and only after body edits.** A change to any declaration (a signature, a
  member added, a function whose result is inferred) compiles everything, as does a change of options, references or
  compiler. Always compiled again: a file with top-level code or state, one whose typing made a top-level type (an
  anonymous class, a regex holder) or used a macro defined in the same compile, one that had errors. A reused file's
  messages are said when the reuse is decided, so they may come before others a full compile says first.
- **Windows is checked by running it there, not in `./bootstrap`.** `install.ps1` runs whole under PowerShell 7 in
  `./bootstrap`'s installer check, and is written for Windows PowerShell 5.1 (its native calls, its zip and tar
  reading), but 5.1 itself and the launchers' Windows side (`hello.exe` starting `hello.dll`) are run on Windows by
  hand. The VS Code extension's Windows launch (`shell: true`) is untested.

## Ownership and effects

- **Rust-inspired borrow contracts.** Nemerle checks call-duration borrows and explicit result origins, and an owned
  value can be handed to an `async` function. Ownership is a policy on the variable, so generic types can be owned as
  they are. Function types lend their arguments by rule, `(x[Reader]:File) -> int`, and carry a
  whole contract, `fun(x[Owner] : File, a[Reader] : File) : File -> [a] \ IO`, handing ownership through them. Types store a borrow with `File[x]` fields
  (`struct LineReader[x]`), checked in the function that has the holder and kept in libraries. Other names for a
  borrowed object (`h.file` after `h.file = f`) are followed by origin sets, and each method's summary of what it
  stores, returns and keeps apart goes into its library; an ordinary .NET call is taken to store nothing. Rules are
  written in parts, `rule Tx { live always; use write, move; exclusive; must; }`: how long (`live call`, `always`, a
  borrow `x`, `x within y`), what for (read, write, lend, move), shared or exclusive, and how often (many, once,
  must). Lifetimes are written only where a borrow is held, as `live x within y`. A borrow ends at its last use, in
  `async` and iterator bodies too, and a closure bound to a local (`def g = () => r.Read(1)`) holds the borrows it
  captures while it is used. Keep ownership opt-in through policies and leave managed memory with the CLR.
- **Owned storage outside a function.** An owned field (`let Keep[Owner] : File`), instance or static, takes an
  owner by a move and disposes what it held; a plain field or static refuses an owner, as a plain binding does. At a
  script's top level, `let f[Owner]` is a local of the top-level code, disposed where it ends: the file's functions
  are given it as an argument, not shared module state.
- **Owned values and handlers.** A handler takes a continuation holding an affine owner or a live borrow with
  `resume[Owner]`, which is called at most once. Interface and virtual slots can publish a one-shot requirement
  for declared effects based on implementations in the same compilation. A later implementation must fit the
  slot's published requirements. Function values that leave an effect with a live owner or borrow remain open.
  A value held across an `await` whose task never ends is not disposed of.
- **Effects where no continuation can be taken.** An iterator, an `async` function or a function given to compiled
  code (`List.Map`, `List.ForEach`) leaves its effects to the handler of whoever steps or calls it, reached directly.
  There the clause either ends with `resume(v)`, called once, or returns without resuming, which ends its `handle` with
  that value (passing the compiled frames between as an exception does). A clause that resumes twice or does more
  after resuming cannot run there: it is a runtime error that says so, not a compile-time one.
- **Flix-inspired regions.** Named regions cover fresh arrays of any element (struct element fields too), loops and
  branches, `@` in loops and in local functions that are only called, and helpers that read, write or allocate in the
  caller's region. `State(r)` is an effect of its own: a helper may do IO and other work, and the caller's region ends
  only `State(r)`. Objects of any class are region storage too, tagged with the region like arrays, and nested storage
  stays in the region. A helper has up to 32 regions, `State(q)` and `State(r)` each its own. Constructors and
  methods that keep to their object are checked and marked in the library (`RegionOwn`), so a region object's state is
  the region's; an override in a sealed class and `base.M()` run their own bodies. Base constructor calls use the base
  constructor’s effect summary. A region may be used in an `async` function, across `await`; storage captured by a
  function value is refused, since the value may outlive the region. Open: calls on objects read out of other storage
  that are not the region's elements.
- **Effects of .NET calls.** An ordinary .NET call counts as `IO`. Looking inside such calls is a later experiment.
- **Testing.** Planned: random programs checked against an oracle, a comparison with `rustc`, and switching the
  checker's rules off one at a time to see which no test notices.

## Deferred facilities

These are design notes for later work.

### Embedded interpreter

Script mode defines how source is written. The interpreter is an execution path for late code supplied to an
application that is already running. A host should be able to evaluate the code in-process through a Nemerle
interface and choose which host operations it exposes. The intended use includes hosts where launching a separate
compiler or executable is restricted. Sandboxed evaluation is a design goal. The host interface, isolation model,
and resource limits remain to be designed.

### Ada 2022 backend and low-level interaction

An Ada 2022 target is deferred until Hoare contracts and the subtype rules it
needs have a foundation. Start with range constraints and the rules that let
callers rely on contracts through subtyping. Use the compiler's typed and
lowered representation before CLR IL emission as the starting point for the
native lowering.

The native release profile can use ARC for managed allocations on that
target. Reuse ownership facts to distinguish moves and borrows from references
that need retain and release. Representation, reference cycles, the ABI,
and the small runtime needed for features such as `Content` still need design.
The interpreter's host interface should be usable from both execution
environments.

### Hoare-style static verification

Ordinary builds enforce preconditions, normal-exit postconditions, and loop
invariants at runtime. Assemblies record preconditions, postconditions, and
declared `writes` paths. The compiler checks direct field and array-element
stores through the receiver and parameters against those paths. The ordinary
footprint check still needs to follow aliases and transitive calls. Checked
subtypes support integer ranges and invariants, Boolean and string
invariants, and enum membership constraints.

`ncc -prove` ([examples](../samples/counter_proof.md)) follows the typed
code of each method with a contract and proves what it states, that
nothing in it stops the program, and what its calls require. It covers
numbers, floats, objects and their fields, arrays, lists, variants,
loops, exceptions and effect handlers. Pinned DLLs supply what was
proved of their methods. The Lean file it also writes is an optional
independent check.

- **Assumptions about objects.** A caller shows an `assume` from what it
  passes, also about every element of a list. For an assumption read from a
  DLL, and for the fields of an object a caller was itself given, it still
  knows only numbers, conditions and lengths.
- **Conditions in `Filter`.** What it keeps is known to come from the list
  even when its condition cannot be read, but not when the condition compares
  with `ReferenceEquals`; `==` is understood.
- **Many claims about one list.** At most 12 questions about the same list
  are kept open in a method; a true claim past that is refused ("it asks too
  much of one list").
- **Writes through another name of `this`.** After `def r = this; r.N = 2` the
  new value is known; after a call that writes it, `r.Set(2)`, it is not.
- **Storage origins.** Export typed origins for local aliases, nested
  object paths, and arrays reached through those paths. Carry disjointness
  and invalidation through alias joins and calls.
- **Binary summaries.** Generalize indexed frames beyond straight-line
  updates and extend reusable summaries to the remaining supported methods,
  including scalar-returning routines. Complex array writers currently
  supply their certified postconditions while the written contents are
  treated as unknown.
- **Proof coverage.** Support general quantified invariants and termination,
  and reason about predicate subtypes beyond integer ranges, including
  strings and enums.

### Prototype dictionaries with Content tracking

Give users a dictionary-like value they can populate with fields as they go. The compiler tracks the known keys,
which keys are definitely present, and the possible `Content` types for each key. A declaration can describe a set
of fields and their allowed types. For example, assigning an integer to `config.port` on one branch and a string
on another leaves both types possible at the join. A field created on just one branch may be absent.

Track those facts on the dictionary's object origin, following the same idea as affine storage tracking. A write
through one alias updates the facts seen through the others. Rebinding one alias to a fresh dictionary gives that
alias a new origin. Syntax and the behavior of computed keys remain open.
