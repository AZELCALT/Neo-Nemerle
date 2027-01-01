# Language facilities: intended behavior and implementation status

This chapter describes the language-facilities development checkpoint. Some
facilities have passed their integration suites; others still need corrections
or final acceptance. A successful compiler build does not establish that every
feature below is ready for production. Existing bootstrap binaries are not
replaced by this source checkpoint.

## Intended behavior

Ownership policies attach to bindings, using `let value[Policy]:Type`.
Standalone policies describe owned, shared, exclusive or immutable access;
policy composition is deferred. Owned bindings transfer rather than duplicate
resources. Cleanup invokes hooks such as `IDisposable` on scope exit, including
exception paths. This works with CLR garbage collection: disposing a resource
does not manually free its managed object. Partial transfers track the remaining
fields or tuple components. Escaping closures that capture owned values must
themselves have an ownership-qualified destination or result.

A result origin list declares which parameters can supply a shared result.
In `: array[int] -> [left, right]`, the method still returns one `array[int]`.
The origin list is checked at compile time and carried in library metadata.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

Choose(left[Reader]:array[int], right[Reader]:array[int], first:bool)
  : array[int] -> [left, right]
{
  if (first) left else right
}

Run():void {
  let left[Owner]:array[int] = array[41];
  let right[Owner]:array[int] = array[42];
  let answer[Reader]:array[int] = Choose(left, right, false);
  System.Console.WriteLine(answer[0]);
  left[0] = 43;
  right[0] = 44;
}
Run();
```

```text
42
```

The body must return a reference tied to a listed shared parameter on every
returning path. The caller treats every listed source as borrowed until the
last use of the result or a checked alias. When control flow prevents the
compiler from proving an earlier end, the loans last through the result's
scope. An indexed selection may return a shared reference to an element, in
which case the loan covers the whole listed owner.
Forwarding a checked result must retain every possible origin in the caller's
contract. Exclusive results continue to use a single checked source.

Shared tuples, checked class fields, and checked closures can carry the same
origins. The compiler records those dependencies on the holder. A field
projection or another checked alias keeps the holder's origins live.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

sealed class View {
  public let Values[Reader]:array[int];
  public this(values[Reader]:array[int]) -> [values] { this.Values = values; }
}

ReadLater(view[Reader]:View):(void -> int) -> [view]
{
  fun() { view.Values[0] }
}

Run():void {
  let values[Owner]:array[int] = array[42];
  let view[Reader]:View = View(values);
  let read[Reader]:(void -> int) = ReadLater(view);
  System.Console.WriteLine(read());
  values[0] = 43;
}
Run();
```

```text
42
```

A constructor that carries origins belongs to a sealed class and initializes
shared fields from its listed parameters. A checked borrowed closure captures
shared views and can be invoked while its origins are live. A shared tuple
can mix checked borrowed references with immutable values. All three use
ordinary CLR storage and calls.

A function type can say how a call lends each argument, in the same form as a
parameter: `(x[Reader] : File) -> int`. A call through such a value borrows the
argument for the call, as a call of a named function does, and only a function
that keeps to the rule goes there. A lambda takes the rule from where it goes;
a local function or a lambda may also write it:

```nemerle
rule Owner { owned; }
rule Reader { shared; }

class File : System.IDisposable
{
  public N : int = 1;
  public Dispose() : void { System.Console.WriteLine("closed"); }
}

Run(f : (x[Reader] : File) -> int) : int
{
  let file[Owner] : File = File();
  f(file) + file.N
}

System.Console.WriteLine(Run(x => x.N + 1));
System.Console.WriteLine(Run(fun (x[Reader] : File) { x.N }));
```

```text
closed
3
closed
2
```

A lambda that keeps its argument (`x => { saved = x; 0 }`) is an error there,
and so is a plain `File -> int` value. A function that only reads may go where
an exclusive borrow is lent, and a plain function type accepts a function that
only reads. Interfaces, overrides and libraries keep the rules.

A function type can carry a whole contract, written like a declaration without
a name or a body: `fun(x[Owner] : File) : int \ IO`. A call through it gives an
`[Owner]` argument away, so the caller no longer has it, and what goes there
takes it and disposes of it. Its result borrows the parameters `-> [...]` names,
and its effect bounds the function that goes there. Without `: R` the result is
`void`:

```nemerle
rule Owner { owned; }
rule Reader { shared; }

class File : System.IDisposable
{
  public mutable N : int = 1;
  public Dispose() : void { System.Console.WriteLine("closed"); }
}

Give(f : fun(x[Owner] : File) : int) : int
{
  let file[Owner] : File = File();
  f(file)
}

Pick(f : fun(a[Reader] : File, b[Reader] : File) : File -> [a]) : int
{
  let x[Owner] : File = File();
  x.N = 42;
  let y[Owner] : File = File();
  let r[Reader] : File = f(x, y);
  y.N = 3;
  r.N
}

System.Console.WriteLine(Give(x => x.N + 41));
System.Console.WriteLine(Pick((a, b) => a));
```

```text
closed
42
closed
closed
42
```

`f(x, y)` borrows `x` only, so `y` can change while `r` is alive. A lambda that
returns `b` there is an error, and so is a function whose parameter is plain
where `[Owner]` gives the argument away. The language server colours rules,
borrows and effects, and those of a function type written in a parameter apart
from the ones around them.

A type can store a borrow without rules. `File[x]` is a `File` borrowed as `x`,
and a type whose fields name `x` holds that borrow, `LineReader[x]`. A function
that names the same borrow in a parameter and its result hands it on:

```nemerle
class File
{
  public mutable N : int;
  public Close() : void { N = 0; }
  public Read() : int { N }
}

struct LineReader[x]
{
  public file : File[x];
  public mutable line : int;
  public this(file : File[x]) { this.file = file; }
  public Next() : int { line++; file.Read() + line }
}

Open(f : File[x]) : LineReader[x] { LineReader(f) }

Use(f : File) : int
{
  def reader = Open(f);
  def first = reader.Next();
  f.Close();          // `reader' is not used after this
  first
}

def file = File();
file.N = 41;
System.Console.WriteLine(Use(file));
```

```text
42
```

While `reader` is used, changing `f` (`f.Close()`, `f.N = 3`) is an error,
reading it is fine, and loops count every pass. A holder stays in the function
that has it: as a local, a receiver, or an argument for a parameter that names
a borrow. Returning it needs a result that names its borrow (`R[x]`), and
storing it in a field, capturing it or giving it to a plain parameter is an
error. What it borrows is read-only through it, and its borrow fields are set
in its constructors from parameters borrowed as they are. A holder can be a
class or a struct, and can hold another holder. Libraries keep all of this.

Whether a call changes the object is read from the code it runs, with everything
that code calls: a property that counts its reads does, and so does a `ToString`
that writes a field. A call of a method that subclasses override, or an interface
declares, counts as all of them. Filling an object the method made itself is fine.

Another name for a borrowed object counts too. A field, a local or a result may
refer to it (`h.file` after `h.file = f`, `Holder(f)`, `h.Set(f)`, or `h.Get()`),
and changing it through that name while the borrow lives is the same error.
Across calls, each method's summary says what it stores where, what it returns,
and which of its arguments it changes while it borrows another; a call that gives
it one object for both is an error:

```nemerle
class File { public mutable N : int; public Close() : void { N = 0; } public Read() : int { N } }
struct LineReader[x] { public file : File[x]; public this(file : File[x]) { this.file = file; } public Next() : int { file.Read() + 1 } }
Open(f : File[x]) : LineReader[x] { LineReader(f) }
class Holder { public mutable file : File; public this(f : File) { file = f; } }

Use(h : Holder, f : File) : int
{
  def reader = Open(f);
  h.file.Close();       // fine here: `h.file` may be another file
  reader.Next()
}

def f = File();
f.N = 41;
System.Console.WriteLine(Use(Holder(File()), f));
```

```text
42
```

`Use(Holder(f), f)` is an error: `Use` changes `h.file` while it borrows `f`, and
there they are the same object. Aliases stay allowed; only a change through one
while the object is borrowed is checked. Libraries keep the summaries.

Only programs that were errors before mean borrows here: `File` takes no type
argument, or `x` is no type. `class Box[x] { items : list[x]; }` is the classic
generic type it always was.

A checked library function can return a borrow of an owned field. The
`BorrowedResult(0)` contract ties the result to the first parameter; the compiler
checks the returned field's origin and keeps that storage borrowed at the caller.
Use a development compiler that supports checked borrowed-field results:

```nemerle
using Nemerle.Imperative;
rule OwnBag { owned; }
rule ReadBag { shared; }
sealed class Bag {
  public let Values[OwnBag]:array[int] = array[42];
}

[Nemerle.Internal.BorrowedResult(0)]
BorrowValues(bag[ReadBag]:Bag):array[int] { bag.Values }

Run():void {
  let bag[OwnBag]:Bag = Bag();
  {
    let view[ReadBag]:array[int] = BorrowValues(bag);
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
Shared and exclusive results may also originate from a private owned field: put the checked
method inside the class so its body can read that field. The compiler records
the origin for loan checking across libraries; this does not make the field
accessible to callers. Private-field rebinding, native managed-reference calls,
generic owners and volatile access have source, script and source-removed DLL
checks. A borrowed result still needs a borrowed destination, even when its
value is an integer:

```nemerle
rule OwnCount { owned; }
rule ReadCount { shared; }
rule WriteCount { exclusive; }
sealed class Counter {
  private let Value[OwnCount]:int = 41;
  [Nemerle.Internal.BorrowedResult(0)]
  public static Borrow(counter[WriteCount]:Counter):int { counter.Value }
  [Nemerle.Internal.BorrowedResult(0)]
  public static Read(counter[ReadCount]:Counter):int { counter.Value }
}
Run():void {
  let counter[OwnCount]:Counter = Counter();
  {
    let value[WriteCount]:int = Counter.Borrow(counter);
    _ = System.Threading.Interlocked.Increment(ref value);
  }
  let answer[ReadCount]:int = Counter.Read(counter);
  System.Console.WriteLine(answer);
}
Run();
```

```text
42
```

Borrowed holders that escape their source scope remain development work.

A simple property getter can carry the same field origin without a handwritten
`BorrowedResult` annotation. Use a development compiler with checked getter-origin
support, as described in the implementation status document.

```nemerle
using Nemerle.Imperative;
rule OwnItems { owned; }
rule ReadItems { shared; }
sealed class Items {
  private let Data[OwnItems]:array[int] = array[40, 2];
  public Values:array[int] { get { Data } }
}
Run():void {
  let items[OwnItems]:Items = Items();
  {
    let view[ReadItems]:array[int] = items.Values;
    System.Console.WriteLine(view[0] + view[1]);
  }
}
Run();
```

```text
42
```

The compiler checks a closed, parameterless getter whose complete body is an
owned-field path. The getter still executes normally. Its result keeps the
receiver's access permissions: a shared receiver cannot produce an exclusive
borrow, and an array result cannot escape into an ordinary mutable binding.
The compiler exports the checked origin for separate library consumers without
exposing the private field. Getters with side effects, type-changing casts or
open virtual dispatch do not receive this proof. Other computed properties
need a separately supported ownership contract.

`copy` produces a deep immutable snapshot, preserving supported graph sharing
and cycles. It must reject unsupported resources rather than silently retain
mutable references. `ref` shares a logical cell; changing a cell's content is
observable through its references. Generic constraints and runtime subtype
schemas must preserve these rules across library boundaries.

Default synchronization protects scope segments that access shared mutable
storage. Calls and coroutine transitions create boundaries between segments.
Proven exclusive storage can avoid unnecessary guards. These guards do
not deadlock each other, but they do not infer an application's transactions or make a
sequence of separate segments atomic; explicit atomic intent remains the
programmer's responsibility.

Effect annotations use formulas such as `\ {}`, `\ IO + State`
and named effect masks. Unannotated functions retain inference. Callable
qualifications must survive assignment, generic storage, returns and separate
compilation. Ordinary eager evaluation remains; laziness is later work.

See [Effects and handlers](15-effects.md) for callable contracts, effect masks,
operation declarations, multishot examples and C# wrappers. The
[macro chapter](09-macros.md#macro-zones) explains how a zone owns its input and
builds its local AST without a separate grammar declaration.

The algebraic-operation syntax is `effect Ask { def ask():int; }`,
`perform Ask.ask()`, and `handle { ... } with { Ask.ask(resume) => ... }`.
Handlers support deep handling and multiple resumptions through
compiler-lowered source calls. Affine or exclusively borrowed values cannot be
duplicated by a multishot continuation. Arbitrary CLR frames cannot be captured;
libraries expose ordinary C#-callable wrappers that resolve effects before
crossing that boundary. The ordinary source handler paths below have passed;
the complete extension still needs final acceptance and boundary work.

For example, this handler resumes the suspended computation twice:

```nemerle
effect Ask { def ask():int; }

Answer():int \ {}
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

The development toolchains have integration checks for the behavior below.
These checks establish the listed cases, not that every installed bootstrap
binary supports this chapter. A complete current-source bootstrap and release
acceptance remain required.

| Facility | Completed integration checks |
| --- | --- |
| Ownership | General ownership, resource cleanup, partial moves, policy fields, affine delegates and escaping owned closures, exceptions, async/iterator cleanup, checked library contracts and C# masks. The earlier closure-storage regression is fixed. |
| Borrowed results | Public/private owned-field origins and aliases, checked simple getters in source and source-removed DLLs, private rebinding and managed addresses, generic/volatile private storage, selected array inputs, index evaluation once, consuming-argument exceptions, native ref/out arguments and struct receivers. |
| Copy and reference | Snapshot and immutable-policy suites, inherited/generic layouts, getters, cycles, sharing, incremental invalidation, local/nonlocal cells and C# read-only boundaries. |
| Synchronization | Source/script execution, repeated parallel compilation, CLR ref-return ordering, multicast callbacks with per-callback storage protection and readonly returns, coordination across DLLs and C# runtime-only deployment. |
| Callable effects | Callable qualification, formulas, inference, generic/field/array storage, library and C# contracts, late diagnostics and incremental invalidation. |
| Source handlers | Deep and multishot handling, saved/forwarded resumptions, nested handlers, abort, catch/finally, loops, pattern matching, callables and separate libraries. Virtual/interface/abstract dispatch, sealed and pure implementations, generic signatures and separately compiled implementations pass. |
| Coroutine handlers | Handler continuations across awaits and yields, multishot awaits, completed/failed awaits, iterator cleanup, mixed async streams and early disposal; source/script execution. |
| Resumable references | Source and scripts retain checked ref/out locations across handlers, including aliases, nested structs, arrays and saved resumptions. Checks include calls through a DLL with producer source removed and closed C# wrappers. |
| Combined facilities | Snapshot handlers, multishot snapshot handlers and higher-kind access inside handlers. Generated helpers are lowered before CLR finalization. |
| Higher-kind access | Constructor/partial applications, arrays, reads/writes, properties, calls, forwarding and polymorphism; recursive constructor demands, separate DLLs, late registration, C# wrappers and incremental body/profile changes. |
| Macro zones | Context-sensitive providers, visibility and hygiene, incremental expansion and saved execution without compiler or macro tooling. |
| Scripting | Core compiler and embedded-host integration, source/artifact/runtime-only execution, REPL behavior and async/binding parity. |
| Type flow | Source/script type changes, origin diagnostics, boxing warnings, emitted storage and CLR metadata. Qualified list constructors and static names retain their meaning when a local has the same name. |

## What remains unfinished

- **Broader borrowed lifetimes:** more precise indexed loans, multiple
  origins for exclusive returns, and support for other kinds of holder or
  unchecked callbacks still need lifetime contracts.
- **Resumable CLR boundaries:** raw CLR by-reference parameters, stack-only
  values and struct `this` cannot be captured for later resumption. General
  resumable construction is unfinished. Resolve effects within ordinary CLR
  construction and public interop boundaries.
- **CLR coroutine boundaries:** handlers within compiler-owned async and iterator
  bodies preserve their explicit continuations across suspension. Capturing and
  replaying arbitrary CLR async or iterator frames remains outside this model;
  keep algebraic effects resolved at public CLR entry points.
- **Cache optimization:** correctness checks include invalidation and recovery.
  A changed snapshot or access requirement may conservatively retype its caller;
  the compiler does not promise IL reuse for every generated scheme.
- **Final acceptance:** the current paired compiler passes the complete 65-case
  type-flow suite and is running the combined facilities and full self-bootstrap
  gates. Editor protocol and packaged-server startup checks pass against it.
  Final bootstrap, installer and book-example variant acceptance are still
  pending. The source checkpoint does not replace tracked bootstrap binaries.

The engineering record in `doc/LANGUAGE-FACILITIES.md` retains exact toolchain
manifests, results and intermediate failure logs. Read this chapter for language
usage and that record for the current build's acceptance evidence.
