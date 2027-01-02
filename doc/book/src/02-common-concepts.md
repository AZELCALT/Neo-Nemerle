# Common concepts

## Values and mutability

The examples open `System.Console` with `using System.Console;`, so `WriteLine` is short for
`System.Console.WriteLine`. Without that line, write the full name.

These examples use braces for blocks. You can also opt into
[`#pragma indent` and colon-led blocks](appendix-syntax.md#indented-blocks),
where indentation determines the body of each block.

`def` binds a name to a value. The binding can't change:

```nemerle
using System.Console;

def answer = 42;
def greeting = "hello";
WriteLine($"$greeting, the answer is $answer")
```

```text
hello, the answer is 42
```

`$"..."` is a string with values spliced in: `$greeting` and `$answer` are replaced by their values, and
`$(a + b)` splices an expression.

Assigning to a `def` is a compile error:

```nemerle,fail
def answer = 42;
answer = 43
```

```text
needed a writable location for assignment target
```

The message goes on to name `answer` and say it is read-only.

When a value really has to change, say so with `mutable`:

```nemerle
using System.Console;

mutable count = 0;
count = count + 1;
count += 10;
count++;
WriteLine(count)
```

```text
12
```

Prefer `def`. A `mutable` tells the reader to watch for changes.

A name can be bound again with a new `def`; the new binding hides the old one from that point on:

```nemerle
using System.Console;

def x = 5;
def x = x * 2;
WriteLine(x)
```

```text
10
```

A name can also be bound again as the other kind: after `def x = 10;`, `mutable x = 20 + x;` makes a new `x` that can
be assigned, and the other way round. A `mutable` written without a type can even be given a value of another type later; that comes at the end of this chapter, in
[Values of several types](#values-of-several-types).

## Three kinds of binding

Nemerle has three ways to bind a name, from the loosest to the strictest:

| | `def` | `mutable` | `let x[Policy] : T` |
|---|---|---|---|
| Can be assigned again | no | yes | yes, a value of `T` |
| Type | its value's, fixed | follows the program: may change with each assignment | always written, fixed |
| Binding the name again | allowed, also with another type (hides the old one) | allowed, with a warning | allowed, with a warning |
| Ownership | ordinary .NET reference | ordinary .NET reference | checked: moves, borrows and cleanup follow the policy |
| Where | anywhere | anywhere | inside a function or block |

A `def` and a `mutable` can hide each other the same way. These two are classic Nemerle; the next sections show the details of `def` and `mutable`.

`def` is rebinding, not changing. Each `def` makes a new name that hides the old one, and code that saw the old one
keeps it:

```nemerle
using System.Console;

def x = 10;
def before = () => x;
def x = "ten";
WriteLine(before());
WriteLine(x)
```

```text
10
ten
```

A `mutable` without a type is one name whose value may change type. The compiler follows the code and knows which
type it has at each point ([Values of several types](#values-of-several-types)):

```nemerle
using System.Console;

mutable value = 42;
WriteLine(value + 1);
value = "forty-two";
WriteLine(value.ToUpper())
```

```text
43
FORTY-TWO
```

A `let` is the strict one: an *affine* binding. It always names a policy (`rule Owner { owned; }`) and a type, and
the type never changes. An owned value has one owner at a time: passing it to a function that takes ownership moves
it, and the old name can't be used after that. When its scope ends, an owned value that is `IDisposable` is disposed:

```nemerle
using System.Console;

rule Owner { owned; }

class Handle : System.IDisposable
{
  public Dispose() : void { WriteLine("closed") }
}

Run() : void
{
  let count[Owner] : int = 1;
  count = count + 1;
  WriteLine(count);
  let handle[Owner] : Handle = Handle();
  WriteLine("working")
}

Run()
```

```text
2
working
closed
```

```nemerle,fail
rule Owner { owned; }

Run() : void
{
  let count[Owner] : int = 1;
  count = "two"
}

Run()
```

```text
expected int, got string
```

```nemerle,fail
rule Owner { owned; }

class Handle : System.IDisposable { public Dispose() : void { } }

Take(h[Owner] : Handle) : void { _ = h }

Run() : void
{
  let handle[Owner] : Handle = Handle();
  Take(handle);
  Take(handle)
}

Run()
```

```text
ownership of `handle': moved on at least one path
```

The next section covers the policies (`owned`, `shared`, `exclusive`, `immutable`) and borrowing.

## Ownership-qualified locals

A `rule` gives a name to one ownership policy. Its body is one of
`owned;`, `shared;`, `exclusive;`, or `immutable;`, or the policy's parts (see
[Rules in parts](#rules-in-parts)). A `let` uses that rule on a local binding
and always states a fixed type:

```nemerle
rule Owner { owned; }
rule Reader { shared; }
rule Writer { exclusive; }

Run() : void {
  let values[Owner] : array[int] = array[41];
  {
    let view[Reader] : array[int] = values;
    System.Console.WriteLine(view[0]);
  }
  {
    let edit[Writer] : array[int] = values;
    edit[0] = 42;
  }
  System.Console.WriteLine(values[0]);
}
Run();
```

```text
41
42
```

An owned binding moves when assigned to another owned binding: its previous
binding can no longer be read until it receives a new value. Reading an
intrinsically immutable scalar into an ordinary binding copies its value.
A shared borrow permits reads; an exclusive borrow permits writes through the
borrow. Borrows last until their enclosing scope ends, so the example uses inner
blocks to release each view before the next access. An exclusive borrow requires
storage the compiler can establish as exclusive, such as a newly allocated array;
an arbitrary object's constructor can publish aliases.

Owned values implementing `System.IDisposable` are disposed when their scope
ends, including exception and early-return paths. Moving transfers that cleanup
responsibility. Replacing an owned value disposes its old value after the new
value has been evaluated successfully. Async suspension keeps ownership alive;
iterator disposal releases the resources held by the suspended iterator.

These policies govern access, ownership transfers, and resource cleanup while
preserving the declared CLR type. Managed memory remains under CLR garbage
collection. Calling `Dispose` releases the resources its implementation manages;
it does not free the managed object or force its finalizer to run. An ordinary
managed value without a cleanup hook needs no generated memory-free operation.

Rules follow ordinary visibility and `using` resolution, including rules from
compiled libraries. Rule composition, escaping borrows, and unqualified calls
that would transfer owned references require additional contracts and are
currently rejected. Naming an ownership rule alone does not establish thread
safety or an atomic operation.

An `async` function can take an owned parameter. The call moves the value into the function, which keeps it across
every `await` and disposes of it when the function ends, also by an exception or a cancellation:

```nemerle
using Nemerle.Imperative;
using System.Threading.Tasks;
rule Owner { owned; }

class Connection : System.IDisposable
{
  public Port : int = 42;
  public Dispose() : void { System.Console.WriteLine("closed") }
}

async Use(connection[Owner] : Connection) : Task[int]
{
  await Task.Yield();
  connection.Port
}

Run() : void
{
  let connection[Owner] : Connection = Connection();
  def port = Use(connection).Result;
  System.Console.WriteLine(port);
}
Run();
```

```text
closed
42
```

The function has to return a `Task` or a `ValueTask`. An iterator, an async stream and an `async void` function cannot
take an owned parameter. No async function can take a borrowed one: a borrow lasts for the call, and the body
goes on after it. A value handed to an async function that never finishes is not disposed of.

### `let` and `mutable` together

An ordinary `mutable` can be given to a `let`. What happens depends on the policy:

- An **owning** `let` refuses it: `=` would give the same array a second name. Write `copy a` to give the `let` its
  own, inner arrays too. The other way round is the same: a `def` or `mutable` takes `copy b` of a `let`. This works for
  arrays whose elements are immutable data; another mutable object still needs a fresh value or a move.
- A **borrowing** `let` (shared or exclusive) is another name of the variable, under the policy's rules. A function's
  parameter can be borrowed the same way.

The written type says what `copy` makes: `array[int]` is an ordinary array that can be changed, and without a type
(`def saved = copy a;`) it is a frozen one.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

Run() : void
{
  mutable a = array[1];
  let own[Owner] : array[int] = copy a;
  a[0] = 9;
  System.Console.WriteLine(own[0]);
  {
    let view[Reader] : array[int] = a;
    System.Console.WriteLine(view[0]);
  }
  a = "now a string";
  System.Console.WriteLine(a)
}
Run();
```

```text
1
9
now a string
```

While the borrow is alive, which is until the end of its block, `a` keeps its type, because the borrow depends on it.
It can still be given another value of that type, and the borrow sees it. A change of type is an error, also when a
function called there makes it:

```nemerle,fail
rule Reader { shared; }

Run() : void
{
  mutable a = array[1];
  let view[Reader] : array[int] = a;
  a = "text";
  System.Console.WriteLine(view[0])
}
Run();
```

```text
`a' is borrowed by `view' and keeps the type array[int] while that is alive
```

An ordinary variable may have other names, so a borrow of one holds only its type. To also stop others from writing
while it is borrowed, borrow from an owning `let`.

### Optional thread contracts

A declaration without a thread contract carries no `Send` or `Sync`
requirement. Normal CLR threading and automatic scope protection still apply.
A blank contract makes no promise about whether a particular value can be moved
or shared safely.

Use a generic bound to require a proof at a checked API. `Send` describes the
value type's eligibility for a transfer. The ordinary ownership rules still
establish whether an actual value can move. `Sync` describes eligibility for
sharing. You can require either or both independently.

```nemerle
using Nemerle.thread_contracts;

AcceptTransfer[T](value : T) : T where T : Send { value }
AcceptShared[T](value : T) : T where T : Sync { value }
def transferred = AcceptTransfer(array[42]);
System.Console.WriteLine(AcceptShared(transferred[0]));
```

```text
42
```

The compiler can prove these bounds for immutable data. An owned array can
meet the transfer bound when its elements meet it. Mutable arrays cannot meet
the sharing bound just because their element types are immutable. Generic
forwarders need their own proof, such as a matching bound. Compiled libraries
carry these requirements in metadata. Publish an ordinary CLR wrapper that
satisfies the bound for any concrete types it exposes to C#.

### Rules in parts

A rule can also be written as its parts: how long it lives, what it may be used
for, whether others may hold it too, and how often it is used up.

| Part | Values |
| --- | --- |
| `live` | `call` (the call it is given to), `always`, or a borrow's name, `live x`, as `File[x]` names it; `live x within y` |
| `use` | `read`, `write`, `lend` (give it to a call or a holder for a while), `move` (give it away) |
| sharing | `shared` or `exclusive` |
| count | `many` (the default), `once` (used up at most once), `must` (given away exactly once before its scope ends) |

The one-word rules are these combinations:

| Rule | Parts |
| --- | --- |
| `owned` | `live always; use read, write, lend, move; exclusive;` |
| `shared` | `live call; use read, lend; shared;` |
| `exclusive` | `live call; use read, write, lend; exclusive;` |
| `immutable` | `live always; use read, lend; shared;` |

A rule allows only the uses it lists. A binding given to a parameter must allow
all the parameter's rule asks for:

```nemerle
rule Mine { live always; use read, write, lend, move; exclusive; }
rule Fill { live call; use write; exclusive; }

Set(a[Fill] : array[int]) : void { a[0] = 42; }

Run() : void {
  let values[Mine] : array[int] = array[0];
  Set(values);
  System.Console.WriteLine(values[0]);
}
Run();
```

```text
42
```

`must` is a linear value: it is not left to its scope, so it is given away on
every path, as a transaction that is committed or rolled back. Calling a function
value whose rule is `once` or `must` uses it up:

```nemerle
rule Tx { live always; use read, write, lend, move; exclusive; must; }
rule Owner { owned; }
class Log { public mutable N : int; }

Commit(t[Owner] : Log) : int { t.N }

Run() : void {
  let t[Tx] : Log = Log();
  t.N = 42;
  System.Console.WriteLine(Commit(t));
}
Run();
```

```text
42
```

A rule that is `live always` and `exclusive` is an owner; it gives its value away
only when it lists `move`. Such a keeper of an ordinary (not disposable) type can
be held across an effect whose handler resumes more than once; an owner that may
move, is counted, or is disposed of by its scope needs `resume[Owner]`.

`live x within y` says what is borrowed as `y` may be held as `x`. With it, a
function may return or store a `y` borrow as its `x` borrow, and its callers keep
both borrowed:

```nemerle
class File { public mutable N : int; }
rule Owner { owned; }
rule In { live x within y; use read, lend; shared; }

Pick(a[In] : File[x], b : File[y]) : File[x] { b }

Run() : void {
  let a[Owner] : File = File();
  def b = File();
  b.N = 42;
  def r = Pick(a, b);
  System.Console.WriteLine(r.N);
}
Run();
```

```text
42
```

### Immutable policies

An immutable variable policy uses `rule Frozen { immutable; }`. Its binding
requires an initializer and cannot be rebound, written through, or passed as a
writable CLR reference. Its declared CLR type stays the same. The compiler
accepts immutable scalars, tuples of immutable values, immutable snapshots, and
sealed data classes or structs whose instance fields are recursively readonly
and immutable, including private fields inherited from base classes. Generic
base arguments are checked after substitution. A readonly field containing a
mutable array is insufficient. Settable properties, including CLR `init`
setters, prevent this proof. Open polymorphic types, unconstrained generic values, native handles, and
resource objects require further proof and are rejected by this policy.

```nemerle
rule Frozen { immutable; }
sealed class Data
{
  public Value : int;
  public this(value : int) { Value = value; }
}
Read(value[Frozen] : Data) : int { value.Value }
Run() : void
{
  let value[Frozen] : Data = Data(42);
  def ordinary : Data = value;
  System.Console.WriteLine(Read(ordinary));
}
Run();
```

```text
42
```

Proven immutable values can be shared, returned, and captured by functions;
their policy does not create a scoped loan. Captured bindings remain readonly.
An immutable policy cannot freeze an existing mutable object through its other
aliases. Use `copy` to construct a snapshot of mutable data first. Instance
methods on non-scalar structs remain conservative because CLR methods can
replace their receiver.

Use an immutable rule in a `where` clause when a generic function needs the
same proof for its type parameter:

```nemerle
rule Frozen { immutable; }
pseudo T;
Identity(value : T) : T where T : Frozen
{
  let stable[Frozen] : T = value;
  stable
}
System.Console.WriteLine(Identity(42));
```

```text
42
```

Each call must supply a provably immutable type. An ordinary mutable class or
array fails that check. Another generic function can forward its parameter
when it declares the same constraint. Classes can also constrain their type
parameters this way. The rule describes an immutability proof; `T` keeps its
ordinary CLR representation. Function effects are checked separately.

A `def` keeps the value a mutable generic cell had:

```nemerle
rule Frozen { immutable; }
Retain[T](value : T, replacement : T) : T where T : Frozen
{
  mutable cell : T = value;
  def saved : T = cell;
  cell = replacement;
  saved
}
System.Console.WriteLine(Retain(42, 43));
```

```text
42
```

The saved binding is readonly and keeps native type `T`. The constraint also supplies a
native element representation for copies of arrays and generated aggregate snapshots:

```nemerle
rule Frozen { immutable; }
RetainFirst[T](value : T, replacement : T) : T where T : Frozen
{
  mutable values : array[T] = array[value];
  def saved = copy values;
  values[0] = replacement;
  saved[0]
}
System.Console.WriteLine(RetainFirst(42, 43));
```

```text
42
```

The array storage is copied. Its elements already have immutable data layouts,
so their native representation remains usable. An unconstrained `T` still needs
a known immutable snapshot representation before it can be copied this way.

A generic `T` can be a struct. To call ordinary reference-type instance methods
through an immutable generic binding, also require `class`, as in
`where T : class, Frozen`. Struct calls still need a checked ownership contract
when they could replace the receiver. An explicit boxed copy has its own storage.

Nemerle stores these constraints in library metadata and checks them when the
library is used. C# cannot check this predicate, so constrained public APIs
require ordinary CLR mask functions for C# callers.

### Immutable snapshots

Use the prefix expression `copy value` when a binding must retain an immutable
snapshot of an array. Nested arrays are copied recursively. The result exposes
read-only indexing and `Length`; its element types are immutable snapshots too.
Changing the source afterward does not change the snapshot. Repeated references
to the same inner array remain shared within that snapshot.

```nemerle
def source = array[array[41]];
def snapshot = copy source;
source[0][0] = 42;
System.Console.WriteLine(snapshot[0][0]);
```

```text
41
```

An array snapshot has the CLR type `Nemerle.snapshot_runtime.FrozenArray[T]`,
which implements `System.Collections.Generic.IReadOnlyList[T]`. C# callers can
read its elements and cannot assign to them. A copy evaluates its source once.
Immutable scalar values can be copied directly. Opaque resources marked
`[Nemerle.Internal.ReferenceOnly]` cannot be copied. A compiler error reports
an element type that has no supported immutable representation; there is no
shallow-copy fallback. Copying mutable data contributes the `State` effect.

Already immutable data keeps its CLR type. The compiler checks the complete
reachable instance layout, including inherited fields; a reference type must be
sealed. A copy can retain an immutable reference because its data cannot change.
An immutable struct is copied as a readonly value, so a method cannot replace
the snapshot's struct receiver. The same rules apply inside frozen arrays and
to generic parameters constrained by an `immutable` policy.

```nemerle
class Parent
{
  public Value : int;
  public this(value : int) { Value = value; }
}
sealed class Item : Parent
{
  public this(value : int) { base(value); }
}
mutable source = Item(41);
def snapshot : Item = copy source;
source = Item(42);
System.Console.WriteLine(snapshot.Value);
```

```text
41
```

For mutable data in a class that directly extends `object`, or a user-defined struct, the compiler generates
an immutable companion when it encounters a copy. Instance fields are copied
recursively, including private fields. Public fields remain readable; setters
and ordinary methods are omitted. A source property getter is rechecked against
the immutable fields and must satisfy an empty effect contract. A getter that
mutates state is rejected. Copying does not rerun the source constructor.

```nemerle
class Node
{
  public mutable Value : int = 41;
  public mutable Next : Node;
}
def source = Node();
source.Next = source;
def snapshot = copy source;
source.Value = 42;
System.Console.WriteLine(snapshot.Next.Value);
System.Console.WriteLine(System.Object.ReferenceEquals(snapshot, snapshot.Next));
```

```text
41
True
```

Tuples are copied element by element into tuples of snapshot element types.
Readonly tuple fields are initialized through internal capture constructors.
This also preserves cycles through reference tuples and shares repeated inner
objects across tuple and array elements.

This preserves cycles and sharing across object and array fields. Null references
remain null. `IDisposable` objects and objects with finalizers are reference-only.
Generic data classes keep separate source and snapshot argument types: for
example, a field of type `T` in `Box[array[int]]` becomes a frozen array in its
snapshot. Generic constraints on the source type remain in force. A copy needs
known snapshot representations for its actual arguments; an unconstrained type
parameter alone does not supply one. Supported data-class inheritance preserves
base fields and readonly getters, including generic bases:

```nemerle
class Parent[T]
{
  public mutable Value : T;
  public this(value : T) { Value = value; }
}
class Child[T] : Parent[T]
{
  public this(value : T) { base(value); }
}
def source : Child[array[int]] = Child(array[42]);
def frozen = copy source;
source.Value[0] = 43;
System.Console.WriteLine(frozen.Value[0]);
```

```text
42
```

Fields declared as `object` do not yet have generated representations. A
base-typed reference containing a derived object uses the derived object's
snapshot schema when one has been emitted. If the derived class has no schema,
the copy fails instead of discarding its extra data. A statically typed copy
generates the needed class schemas, including those required by its field types.
Demand for a base schema also discovers source subclasses with field-only
layouts. Resource and opaque layouts are skipped. Subclasses that declare
getters still require their own statically requested schema; automatic getter
projection is not yet supported.

Shared references must have compatible snapshot representations. If one field
keeps a readonly object in its native CLR type while another requires a base
snapshot companion for that same object, the copy rejects the incompatible
views. It does not silently turn one shared object into two unrelated values.

A library that uses `copy` emits its companion alongside the original class.
Consumers can reuse that schema after the source is gone, and C# can read its
public readonly fields. For mutable layouts, a library without a schema must provide a snapshot
factory in its own assembly; the consumer cannot inspect its private fields.

`copy(value)` and `copy (value)` remain ordinary function calls, so existing
functions named `copy` keep working. Use `copy source` for a snapshot.
Nothing is copied unless you ask. `def saved = values;` names the same array, list or
object that `values` holds, so a change made inside it is seen through both names, as
in classic Nemerle:

```nemerle
mutable values = array[1];
def same = values;
def saved = copy values;
values[0] = 2;
System.Console.WriteLine(same[0]);
System.Console.WriteLine(saved[0]);
```

```text
2
1
```

The exception is a `let`: an ordinary `def` or `mutable` cannot become a second name of
a value an ownership policy protects, so `copy` has to be written there
([`let` and `mutable` together](#let-and-mutable-together)).

To keep tracking a local cell, use `def view = ref values;`. To retain the current
mutable reference value independently of later cell replacements, use a mutable
binding such as `mutable previous = values;`. These have different meanings:
`ref` follows the original cell, while the mutable binding holds its current value.
Macro-generated bindings retain their existing semantics.

### Sharing a local cell explicitly

Inside a function, `def view = ref value;` gives another name to the original
local storage cell. Reads and writes through either name reach that cell. This
also works when an untyped mutable changes its type: both names use the same
flow checks and the same complete set of possible types.

```nemerle
Run() : void
{
  mutable value = 41;
  def view = ref value;
  value = "abcd";
  System.Console.WriteLine(view.Length);
  view = 42;
  System.Console.WriteLine(value);
}
Run();
```

```text
4
42
```

A reference does not read or copy the current value when it is declared. The
cell must still be initialized before a read. Referencing a read-only cell does
not make it writable. Closures capture the original cell, and an alias to an
alias still reaches that same cell. Rebinding a `def` name declares a new
binding; an existing reference continues to name the cell it originally chose.

An ownership-qualified cell retains its policy through a reference: moving its
value invalidates reads through every name, shared borrows still forbid writes,
and an alias adds no second cleanup obligation. An escaping closure still needs
the ownership contract required for its captured cell.

A reference can state the cell's type when that type stays fixed:

```nemerle
Run():void
{
  mutable value:int = 41;
  def view:int = ref value;
  view = 42;
  System.Console.WriteLine(value);
}
Run();
```

```text
42
```

The annotation must match the cell's stable type. A reference to a `string` cell
cannot be widened to `object`, since writing another object through that view
would break the original cell's type. Use an untyped reference for a cell that
changes type; its reads and writes keep the original flow checks. An annotation
does not initialize the cell, make a read-only cell writable, or change its
ownership policy.

References also select object fields, static fields and array slots:

```nemerle
class Counter {public mutable Value:int=41;}
Run():void
{
  def counter=Counter();
  def field=ref counter.Value;
  def values=array[0];
  def slot=ref values[0];
  field++;
  slot=field;
  System.Console.WriteLine(values[0]);
}
Run();
```

```text
42
```

The receiver and each array index are evaluated once, when the reference is
declared. Null receivers and invalid indices fail at that declaration. Reassigning
the receiver variable later does not redirect the reference. Closures retain the
selected storage, including fields inside local structs and array elements.
Readonly fields remain readonly; CLR constants have no storage to reference.
An ordinary `def` of a field names the value the field has then, and nothing is copied.

You can also alias a CLR `ref` or `out` parameter inside its function. Such an
alias retains the parameter's managed-reference lifetime and cannot be captured
by an escaping closure. Selecting an object field through a `ref` object parameter
retains the selected object; selecting a field inside a `ref` struct parameter
still depends on that parameter's lifetime.

Properties and temporary struct values currently require an explicit accessor
boundary. A reference into struct `this` cannot escape its function. Ownership-qualified nonlocal
storage still needs projection-loan support; these references do not bypass the
ownership checker. Passing `ref view` to a function remains an ordinary CLR
reference argument. References add no CLR wrapper type or public signature
requirement.

### Automatic scope protection

The compiler protects accesses to mutable object fields, static fields, captured
cells, and array elements with CLR monitors. Aliases use the monitor belonging
to the same storage object. An arithmetic update such as `counter.Value =
counter.Value + 1` keeps that protection through the read and write:

```nemerle
using Nemerle.Imperative;
class Counter { public mutable Value:int; }
Run():void
{
  def counter=Counter();
  def Work():void
  {
    repeat(1000) counter.Value=counter.Value+1;
  }
  def first=System.Threading.Thread(Work);
  def second=System.Threading.Thread(Work);
  first.Start(); second.Start();
  first.Join(); second.Join();
  System.Console.WriteLine(counter.Value);
}
Run();
```

```text
2000
```

An ordinary function call ends the current protected segment. The next access
acquires its current storage again. For example, `counter.Value =
Next(counter.Value)` has a call between its read and write; another thread can
update the counter during that call. Choose an explicit `lock (counter)` around
the complete operation when its intent requires several calls to observe one
state.

The compiler finds such operations itself. A check or read before a call and a
write after it rely on no other thread writing that storage at the call. Every
method's summary, which its DLL carries too, says what it writes and relies on
through its parameters. Where a function runs on another thread (handed to
`Thread`, `Task.Run`, `Parallel` and the like), each rely is held against what
runs at the same time: the other started functions, the code that starts them
from the first start on, and the same function when it may run more than once.
When one of them writes that storage, it is a *logic race*. It is not a data
race, since each access is locked, but the operation as a whole is not. A logic
race is an error by default; `-logic-races:warning` makes it a warning and
`-logic-races:off` turns the check off. An explicit `lock` around the operation,
or storage that nothing else writes, keeps it quiet. One object under two names is one
object: after `def k = account` or `def k = Find()`, a race through `k` is found as well.
A thread that a method starts and
does not wait for is held against what its callers do afterwards, until one of them waits
(`Join`, `Wait` and the like). Explicit locks use the same object monitors. The lock is
kept over an operator, `Math`, the length and comparison of strings, and a class's use of
its own automatic properties, since none of them runs other code. Automatic protection is
released on exceptional exits and physical async/iterator suspension; it does
not infer transaction boundaries.

Two threads that use the same objects in opposite orders do not wait for each other
forever. A segment that uses several objects locks them all before its first access, or
none of them while one is busy. When the objects are only found along the way, as in
`p.Next.X` or a loop over objects, one such segment runs at a time. An explicit `lock`
keeps its lock over the calls inside it, so it can still deadlock: with another `lock`
nested in the opposite order, or with a segment that finds the same objects along the
way in the opposite order.

Passing a field or array element by CLR `ref`/`out`, or invoking a method on a
mutable struct stored there, carries the storage identity into the callee.
Nested calls forward it. Delegate calls retain the original argument evaluation
order and locations, including multicast calls. Immutable snapshot backing
storage, non-escaping fresh local arrays, and arrays proven exclusive by
ownership analysis can omit protection;
the name of an affine rule alone is insufficient proof.

Code compiled by another CLR language does not automatically take these locks.
Use explicit synchronization when that code also accesses shared storage.
A direct C# call to a Nemerle `ref` function supplies an address without its
containing object's identity, so it uses a conservative fallback. For cooperation
with ordinary Nemerle field or array accesses, expose a library wrapper that
accepts the containing object or array and passes the member by `ref` inside
Nemerle. The wrapper has an ordinary CLR signature and needs only the runtime
when deployed.

### Shared parameters

A named function can borrow an argument for one call with `name[Reader]:T`.
The body can read through that parameter and take another shared view. It cannot
write through it, store it in an unqualified binding, return it, or capture it in
an escaping function. The caller can use its original binding again after the
call, including when an exception unwinds the call.

An ordinary managed function can also borrow a checked argument for a call
when the compiler proves the parameter stays inside the function. Direct
reads of scalar array elements or fields require shared access. Writes
require exclusive access. An inferred access summary is available to
Nemerle callers through compiled library metadata. Callers with ordinary
arguments use the same CLR method as before. Use explicit policies for
ownership transfers, borrowed results, and calls where the compiler cannot
prove how the callee uses the argument.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

First(values[Reader]:array[int]):int { values[0] }

Run():void
{
  let numbers[Owner]:array[int] = array[42];
  System.Console.WriteLine(First(numbers));
  numbers[0] = 43;
  System.Console.WriteLine(numbers[0]);
}

Run();
```

```text
42
43
```

The argument can be an ownership-qualified binding, a fresh array, or a scalar
value. Later arguments cannot write to a binding already borrowed by an earlier
argument. Implementations of an interface or virtual method preserve its parameter
contract. The contract also survives compilation into a DLL.

An exclusive parameter uses a rule such as `rule Writer { exclusive; }`.
It can mutate the borrowed storage. The caller must pass a binding whose
storage is known to be exclusive, or a fresh array. Later arguments cannot
access that same storage while the loan is active. The caller can use the
binding again when the call returns or throws.

An owned parameter takes ownership. Declare it on a static method or a
method on a reference type, with an explicit return type. Virtual methods and
interface declarations carry the same contract. After the call, the caller must reinitialize a moved
binding before using it again. The callee is responsible for cleanup once
it starts; if argument evaluation or type initialization fails first, the
caller's scope still disposes the resource. Give a fresh disposable
resource an owned local before passing it. Consuming methods cannot be
async or iterators.

```nemerle
rule Owner { owned; }
rule Writer { exclusive; }

SetFirst(values[Writer]:array[int]):void { values[0] = 42; }
static PrintAndTake(values[Owner]:array[int]):void
{
  System.Console.WriteLine(values[0]);
}

Run():void
{
  let numbers[Owner]:array[int] = array[0];
  SetFirst(numbers);
  PrintAndTake(numbers);
}
Run();
```

```text
42
```

Call an ownership-qualified parameter directly from Nemerle. For C# callers
or a function value with an ordinary CLR signature, expose a library wrapper
that supplies a checked argument.

Mark a synchronous factory with `[Nemerle.Internal.OwnedResult]` when its
result transfers ownership to its caller. Every returning path must produce
fresh storage or move an owned binding. The caller puts the result directly
into an owned binding or assignment.

```nemerle
rule Owner { owned; }

class Resource : System.IDisposable
{
  public Dispose():void { System.Console.WriteLine("closed"); }
}

[Nemerle.Internal.OwnedResult]
static Open():Resource
{
  let resource[Owner]:Resource = Resource();
  resource
}

Run():void
{
  let resource[Owner]:Resource = Open();
  System.Console.WriteLine("using resource");
}
Run();
```

```text
using resource
closed
```

Returning a binding moves it out of the callee. The result stays protected
while the callee runs its remaining cleanup. If cleanup throws, the pending
result is disposed. After a successful return, the caller owns cleanup.

Owned results support static methods and methods on reference types, including
virtual and interface calls. Use an owned local before passing a factory result to another call,
so it has cleanup if evaluation of a later argument throws.

For a virtual or interface API, repeat parameter policies and result attributes
in each implementation. An override cannot add, remove or change these contracts.
The caller transfers ownership to the actual implementation selected by CLR
dispatch; receiver and argument expressions still run once, in source order.

```nemerle
rule Owner { owned; }

class Ticket : System.IDisposable
{
  public Dispose():void { System.Console.WriteLine("closed"); }
}

interface IFactory
{
  [Nemerle.Internal.OwnedResult] Make():Ticket;
  Take(ticket[Owner]:Ticket):void;
}

class Factory : IFactory
{
  [Nemerle.Internal.OwnedResult] public Make():Ticket { Ticket() }
  public Take(ticket[Owner]:Ticket):void { () }
}

Run():void
{
  def factory:IFactory = Factory();
  let ticket[Owner]:Ticket = factory.Make();
  factory.Take(ticket);
}
Run();
```

```text
closed
```

Consuming methods cannot also have CLR `ref`/`out` parameters. An owned-result
method without consuming inputs can use ordinary `ref`/`out` parameters, including
through virtual dispatch. These arguments still refer to the caller's original
locations; ownership applies to the returned value.

```nemerle
using Nemerle.Imperative;
rule Owner { owned; }

class Factory
{
  [Nemerle.Internal.OwnedResult]
  public virtual Next(value:ref int):array[int]
  {
    value++;
    array[value]
  }
}

Run():void
{
  mutable number:int = 41;
  let values[Owner]:array[int] = Factory().Next(ref number);
  System.Console.WriteLine(number);
  System.Console.WriteLine(values[0]);
}
Run();
```

```text
42
42
```

A borrowed result names the parameter it borrows with
`[Nemerle.Internal.BorrowedResult(0)]`. Parameter indices start at zero.
The parameter must have a shared or exclusive policy, and the result preserves
its type and borrow mode. The returned value must refer to that parameter.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

[Nemerle.Internal.BorrowedResult(0)]
static View(values[Reader]:array[int]):array[int] { values }

Run():void
{
  let numbers[Owner]:array[int] = array[42];
  {
    let view[Reader]:array[int] = View(numbers);
    System.Console.WriteLine(view[0]);
  }
  numbers[0] = 43;
  System.Console.WriteLine(numbers[0]);
}
Run();
```

```text
42
43
```

The caller binds the result to a borrowed `let`. The source stays borrowed
for that binding's scope. An exclusive result can initialize a shared view;
a shared result cannot initialize an exclusive view. Source tracking also
survives a compiled library boundary.

Ownership-qualified results require synchronous static methods or
methods on reference types. Async methods and iterators cannot
return these results. Borrowed results refer to a complete parameter value;
a field or element needs a separate lifetime contract.

A library can expose an ordinary CLR wrapper with
`[Nemerle.Internal.OwnershipMask]`. Its body still checks the declared
parameter and result policies. Callers use an ordinary CLR signature, so C#
can call the wrapper directly.

```nemerle
rule Owner { owned; }

class Resource : System.IDisposable
{
  public Dispose():void { System.Console.WriteLine("closed"); }
}

[Nemerle.Internal.OwnedResult]
static Open():Resource { Resource() }

[Nemerle.Internal.OwnershipMask, Nemerle.Internal.OwnedResult]
public OpenForClr():Resource { Open() }

def resource = OpenForClr();
System.Console.WriteLine("using resource");
resource.Dispose();
```

```text
using resource
closed
```

A mask takes responsibility for its owned inputs when its body starts.
Its shared inputs remain read-only inside the wrapper. An owned result stays
protected through the wrapper's cleanup, then responsibility passes to the
CLR caller. A borrowed result becomes an ordinary CLR reference. The wrapper
author chooses those policies, and CLR callers follow that ownership
agreement. Ownership masks require synchronous static methods or concrete
methods on reference types. A virtual override must preserve the mask declaration
as well as its parameter and result contracts.

### Policies on elements

An array's elements are slots without names. A policy for them is written
where the slot is, inside the type: `array[File : Reader]` is an array whose
elements are `Reader` borrows. Each element is a borrow of whoever was stored
there, held while the array's binding lives. Nested arrays work the same:
`array[array[File : Reader] : Owner]`.

```nemerle
rule Owner { owned; }
rule Reader { shared; }

class File { public mutable N : int; public this(n : int) { N = n } }

Read(f[Reader] : File) : int { f.N }

Run() : void
{
  let f[Owner] : File = File(20);
  let g[Owner] : File = File(22);
  {
    let a[Owner] : array[File : Reader] = array(2);
    a[0] = f;
    a[1] = g;
    System.Console.WriteLine(Read(a[0]) + Read(a[1]))
  }
  f.N = 1;
  System.Console.WriteLine(f.N)
}

Run()
```

```text
42
1
```

While `a` lives, `f` and `g` are borrowed by it, so writing `f.N` there is an
error. After `a`'s block ends, `f` is free again. The slot also decides what
an element can do:

- `Reader`: an element lends only shared borrows;
- `Writer`: an element may lend an exclusive one, and its source can't be read
  while the array lives;
- `Owner`: storing a value moves it into the array.

An element never escapes into an unqualified binding or call. A binding
without a rule, such as `def x = a[0]` or a `foreach` variable, is bound by
its slot: it becomes a borrow of the array for its scope. An array holding
borrows can't be returned or stored past their scope, and it needs an
ownership-qualified binding of its own.

Two elements of one array can be borrowed at the same time, even
exclusively, when their indices are known to differ. That holds for two
constants (`a[0]` and `a[1]`), for `a[i]` and `a[i + 1]`, and under a
condition on the way, such as `when (i != j)`, the `else` of `if (i == j)`, a
`when (i == j) throw ...` before the call, or `requires i < j`. The indices must
be immutable. Otherwise the two borrows overlap, and the error says so.

Any generic type's arguments take slot policies the same way:
`List[File : Reader]` or `Dictionary[string, File : Owner]`. A generic method
gets values of its type parameter only from its slots or its arguments. So a
parameter of that type (`Add`, the indexer's setter) stores into the slot, and
a result of that type (the indexer, `First`) reads one, unless the method only
looks at the value. The compiler reads that from the method's body. A method
keeps a value when it stores it in a field, an element or a closure, returns
it, or gives it to something that keeps it. A method that only compares or
hashes the value, or gives it to methods that only look, lends it for the
call. The profile is written into the compiled assembly, so a library's
callers see it too. .NET's own collections have no such profile, so their
query methods (`Contains`, `IndexOf`, `Remove` and the like) are known by
name. A method that calls itself keeps what it is given.

## Types and inference

Every value has a type, fixed at compile time. You rarely write it down: the compiler infers types from how values are
used. When you want to, write the type after a colon:

```nemerle
using System.Console;

def small : int = 7;
def big : long = 7;
def ratio = 1.5;            // double
def name = "Nemerle";       // string
def yes = true;             // bool
def letter = 'n';           // char
WriteLine($"$(small.GetType().Name) $(big.GetType().Name) $(ratio.GetType().Name) $(name.GetType().Name) $(yes.GetType().Name) $(letter.GetType().Name)")
```

```text
Int32 Int64 Double String Boolean Char
```

The basic types are .NET's: `int`, `long`, `short`, `byte`, `double`, `float`, `decimal`, `bool`, `char`,
`string`, and `object` at the top. Nemerle adds its own on top of them, such as `list[T]` and `option[T]`, which
later chapters meet.

`:>` converts a value to another type and checks at run time. `:` only states a type the value already has:

```nemerle
using System.Console;

def d = 3.9;
def i = d :> int;
def o : object = "text";
def s = o :> string;
WriteLine($"$i $s")
```

```text
3 text
```

C#'s way of writing it, `(T)x`, is the same conversion. It applies to the operand as a prefix operator does, so
`(double)a / b` divides a `double`, and `(int)(a * b)` converts the product:

```nemerle
using System.Console;

def a = 7;
def b = 2;
def ratio = (double)a / b;
def product = (int)(a * b);
def o : object = "text";
def s = (string)o;
WriteLine($"$ratio $product $s")
```

```text
3.5 14 text
```

Parentheses are a conversion when they hold a type and an operand follows: a name, a literal, `(`, `!`, `~` or `$`,
and `+` or `-` after a built-in type's name (`(int)-x`; `(a) - b` subtracts). `(f)(x)` stays a call when `f` is a
value, and converts when `f` names a type. Like `:>`, the conversion checks at run time: `(byte)300` throws an
`OverflowException` (inside `unchecked (...)` it gives 44, as in C#).

## Functions

A function lists its parameters with their types, then its return type after a colon. The body is a block, and the
block's value is its last expression. There is no `return` statement:

```nemerle
using System.Console;

Add(a : int, b : int) : int
{
  a + b
}

Greet(name : string) : void
{
  WriteLine("Hello, " + name)
}

WriteLine(Add(2, 3));
Greet("world")
```

```text
5
Hello, world
```

`void` means "no value". Functions declared at the top of a file belong to the file's module. Their order doesn't
matter, and top-level statements can call functions defined further down.

A function's return type may be left out: its result is the type its body gives, so `Twice(n : int) { n * 2 }`
returns an `int`. (One whose return points give different types is in
[Values of several types](#values-of-several-types).)

Inside a block, `def` declares a *local* function. Its parameter and return types may be left out; they are inferred:

```nemerle
using System.Console;

def square(x) { x * x }
def area(w, h) { w * h }
WriteLine(square(9) + area(2, 3))
```

```text
87
```

Local functions can call themselves, so they are also the usual way to write a loop:

```nemerle
using System.Console;

def sum(n, acc)
{
  if (n == 0) acc else sum(n - 1, acc + n)
}
WriteLine(sum(100, 0))
```

```text
5050
```

A call in tail position, like `sum(n - 1, acc + n)` here, becomes a jump, so the stack doesn't grow.

### Declaring generic names

`pseudo` declares generic names for the next function or type declaration:

```nemerle
pseudo T;
Identity(value:T):T { value }
System.Console.WriteLine(Identity(42))
```

```text
42
```

The binding ends with that declaration. It does not make `T` generic elsewhere in the file; a concrete type named
`T` remains an ordinary type outside it. Existing explicit parameter lists, such as `Identity[T](value:T):T`, also
declare their parameters. Do not combine both forms on the same declaration.

## Comments

```nemerle
// a line comment
/* a block comment */
/// a documentation comment, attached to the declaration that follows
Twice(x : int) : int { x * 2 }

System.Console.WriteLine(Twice(4))
```

```text
8
```

## Control flow is made of expressions

`if` with an `else` is an expression with a value. Both branches then have the same type:

```nemerle
using System.Console;

def temperature = 31;
def feeling = if (temperature > 25) "hot" else "fine";
WriteLine(feeling)
```

```text
hot
```

Without an `else`, `if` is a statement: it does something when the condition holds, and has no value (so it cannot
be the value of a `def`). `when` says the same, and `unless` does it when the condition does *not* hold:

```nemerle
using System.Console;

def n = 7;
if (n > 5) WriteLine("more than five");
when (n > 6) WriteLine("more than six");
unless (n % 2 == 0) WriteLine("odd")
```

```text
more than five
more than six
odd
```

A block `{ ... }` is an expression too. Its value is the value of its last expression:

```nemerle
using System.Console;

def total =
{
  def a = 10;
  def b = 32;
  a + b
};
WriteLine(total)
```

```text
42
```

### Loops

`while`, `do ... while`, `for` and `foreach` work as in C-like languages:

```nemerle
using System.Console;

mutable i = 0;
while (i < 3) { Write(i); i++ }
WriteLine();

for (mutable j = 3; j > 0; j--) Write(j);
WriteLine();

foreach (fruit in ["apple", "pear"]) WriteLine(fruit);

foreach (letter in ["a", "b", "c"] with index) WriteLine($"$index $letter");

repeat (3) Write("*");
WriteLine()
```

```text
012
321
apple
pear
0 a
1 b
2 c
***
```

`foreach ... with index` numbers the elements from 0. `repeat (n)` runs its body n times.

A statement may continue on the next line, as with `else` and the `catch` of a `try`:

```nemerle
using System.Console;

def n = 3;
if (n > 2)
  WriteLine("big")
else
  WriteLine("small")
```

```text
big
```

## Facts, properties and assumptions

Four statements say something about the program that the compiler checks while it
compiles. No option is needed, and `-prove:DIR` writes the proofs out.

A `property` is about every value of the names nothing else defines. It is proved
once, from the code of the functions it calls, and later proofs may use it:

```nemerle
Sum(n : int) : int { if (n <= 0) 0 else n + Sum(n - 1) }

property { Sum(x) >= 0 }
property { Sum(10) == 55 }
System.Console.WriteLine(Sum(4));
```

A property says what a call returns when it returns. An `x` whose sum does not fit
an `int` stops the program with an overflow, so the property says nothing about it.
The arithmetic written in the property itself must have a value for every `x`:
`F(x) < x + 1` is an error that names `x = 2147483647`, where `x + 1` does not fit.
Write `x == 2147483647 || F(x) < x + 1`.
The same goes for `a / b` and `a % b`: a claim has to leave out `b == 0`, and `-2147483648 / -1`, which
does not fit. Otherwise both follow the language: rounded toward zero, the remainder with the sign of `a`.
A property that is wrong is an error that names a value: `Sum(x) <= 20` is reported
as false for `x = 7`.

A `fact` must hold where it is written and until its block ends. An assignment that
could break it is an error at that assignment:

```nemerle
Clamp(n : int) : int
{
  mutable m = if (n < 0) 0 else n;
  fact { m >= 0 }
  when (m > 100) m = 100;
  m
}
System.Console.WriteLine(Clamp(-5));
```

In a class, a `fact` is about the fields of every object of it. It holds whenever other
code can look at the object: a constructor must establish it, and a method may break it
only until its next call, its end or a point where it can stop with an exception:

```nemerle
public class Tank
{
  mutable level : int;
  size : int;
  fact { 0 <= level && level <= size }

  public this(size : int) { this.size = if (size < 0) 0 else size }
  public Fill(n : int) : void { when (n >= 0 && n <= size - level) level = level + n }
  public Level : int { get { level } }
}

def tank = Tank(10);
tank.Fill(7);
tank.Fill(7);
System.Console.WriteLine(tank.Level);
```

```text
7
```

Without the test in `Fill`, the assignment is an error that names values which break the
fact. The whole program is read for this, so it does not matter which file a write is in.
A library must not let its users write such a field: give it a property with a private
setter.

Inside the class's own methods the class's fact is known, so a method can build on it, and
`requires` and `ensures` work there as in any function. `old(e)` is what `e` was when the
method started. A caller knows what a method it calls ensures:

```nemerle
using Nemerle.Assertions;

public class Counter
{
  mutable count : int;
  fact { 0 <= count && count <= 1000 }

  public Step() : void
    requires count < 1000
    ensures count == old(count) + 1
  { count = count + 1 }

  public Twice() : int
    requires count < 900
  {
    def before = count;
    Step();
    Step();
    fact { count == before + 2 }
    count
  }
}

System.Console.WriteLine(Counter().Twice());
```

```text
2
```

A loop needs nothing extra. The prover finds what every round keeps, such as a counter that
stays between its start and its limit, or two that move together, and after the loop it
knows that the condition no longer holds:

```nemerle
using Nemerle.Assertions;

public class Row
{
  mutable filled : int;

  public Fill(n : int) : int
    requires n >= 0
    ensures value == n
  {
    filled = 0;
    while (filled < n) filled = filled + 1;
    fact { filled == n }
    filled
  }
}

System.Console.WriteLine(Row().Fill(4));
```

```text
4
```

A method that a subclass can override promises its callers nothing here, because the override
need not keep the promise.

A call changes only the fields that the method, or anything it calls, can write:

```nemerle
public class Meter
{
  mutable total : int;
  mutable calls : int;
  Note() : void { calls = calls + 1 }
  public Reset() : void
  {
    total = 0;
    Note();
    fact { total == 0 }
  }
}
def m = Meter();
m.Reset();
System.Console.WriteLine("reset");
```

If `Note` wrote `total` too, only what the class's fact or an `ensures` of `Note` says would still be known, and
the error would say that `total` may be changed by the call to `Note`, and at which line. Some calls can run code that nobody
can see here: a method a subclass can override, a function passed in, a library method that may call
back. After those every field is unknown, and the error says which call it was and why.

A library written in Nemerle that makes claims of its own also says, in its DLL, what each public method's
`ensures` promises and which fields it can write. Claims in a program that uses the library know both,
as they do for a method in the same program.

A claim can call functions, and a result is known from the code that gave it, without an `ensures`:

```nemerle
class Shelf
{
  public mutable books : int;
  public IsFull() : bool { books >= 10 }
}
module Library
{
  Clamp(n : int) : int { if (n < 0) 0 else if (n > 9) 9 else n }

  public Fill(shelf : Shelf, wanted : int, days : array[int]) : void
  {
    def n = Clamp(wanted);
    fact { n >= 0 && n <= 9 }
    when (shelf != null)
    {
      shelf.books = n;
      fact { !shelf.IsFull() }
    }
    when (days != null && days.Length > 1)
    {
      days[0] = n;
      days[1] = 7;
      fact { days[0] == n && days[1] == 7 }
    }
  }
}
Library.Fill(Shelf(), 40, array[0, 0]);
System.Console.WriteLine("filled");
```

```text
filled
```

A function in a claim may only look: one that may change what the claim is about, may stop with an
exception there, or can be overridden is an error that names it. Two variables may hold one object, so
a write through one makes the same field of the other unknown, unless they are known to be the same.
The same goes for arrays.

What a constructor gives a new object is known in the same way, and so is what `Exists`, `ForAll`, `Filter`
and `Contains` say about a list, whatever is in it:

```nemerle
class Names
{
  public Ids : list[int];
  public this(ids : list[int]) { Ids = ids }
  public Has(id : int) : bool { Ids.Exists(known => known == id) }
  public Add(id : int) : Names { if (Has(id)) this else Names(id :: Ids) }
}
module Register
{
  public Enter(names : Names, id : int) : void
  {
    when (names != null && names.Ids != null)
    {
      def more = names.Add(id);
      fact { more.Has(id) }
    }
  }
}
Register.Enter(Names([1, 2]), 3);
System.Console.WriteLine("entered");
```

A loop that fills a list keeps what the claims after it need, and a fact inside a method is known to
everyone who calls it:

```nemerle
sealed class Tags
{
  public All : list[string];
  fact { All.ForAll(tag => tag != null) }
  public this(all : list[string])
  {
    assume { all != null && all.ForAll(tag => tag != null) }
    All = all
  }
  public Has(tag : string) : bool { All.Exists(known => known == tag) }
  public Add(tag : string) : Tags { if (tag == null || Has(tag)) this else Tags(tag :: All) }
  public Covers(other : Tags) : bool { other.All.ForAll(Has) }
  public Join(other : Tags) : Tags
  {
    mutable result = this;
    foreach (tag in other.All) result = result.Add(tag);
    fact { result.Covers(this) }
    result
  }
}
module Labels
{
  public Merge(a : Tags, b : Tags) : void
  {
    when (a != null && b != null) { fact { a.Join(b).Covers(a) } }
  }
}
Labels.Merge(Tags(["x"]), Tags(["y"]));
System.Console.WriteLine("merged");
```

A fact knows which option of its variant a value is, and what that option holds:

```nemerle
using Nemerle.Assertions;
using Nemerle.Imperative;

variant Shape
{
  | Circle { r : int }
  | Square { side : int }
  | Empty

  public Same(other : Shape) : bool
  {
    match ((this, other))
    {
      | (Circle(a), Circle(b)) | (Square(a), Square(b)) => a == b
      | (Empty, Empty) => true
      | _ => false
    }
  }
}

class Drawing
{
  public Check(s : Shape) : void
  {
    def one = Shape.Circle(4);
    fact { one.Same(Shape.Circle(4)) && !one.Same(Shape.Empty()) }
    match (s)
    {
      | Circle(r) when r > 2 => fact { s != null && !s.Same(Shape.Circle(1)) }
      | _ => ()
    }
  }
}

Drawing().Check(Shape.Circle(5));
```

A `match` that names every option and has no `_` stops on `null`, so a claim that
needs one is refused while the value may be `null`.

```text
entered
```

Threads are part of this. The automatic lock is let go at a call, so a class's fact must
hold again by then, and another thread never sees it broken. A proof that needs a field
to stay as it is during a call says so in the method's summary. That is an error, a logic
race, only where a thread that runs at the same time can write the field; the message
names the writer, and an explicit `lock` around the operation settles it.

At the top level of a file, a `fact` is about the file's variables in the same way, from
the values they start with.

In a method, a `fact` may speak of those variables too: it knows what the method wrote
to them, and which calls can change them.

An `assume` is used from where it stands, and has to be shown before the build ends. Where
the method's own code does not decide it, every call of the method must show it first:

```nemerle
using Nemerle.Imperative;

Share(total : int, people : int) : int
{
  assume { people > 0 }
  total / people
}

// (nothing here says what `people` is: the callers of `Each` are asked in its place)
Each(people : int) : int { Share(100, people) }

Read(text : string) : int
{
  def people = int.Parse(text);
  if (people > 0) Each(people) else 0
}

foreach (n in [Each(4), Read("5"), Read("0")]) System.Console.WriteLine(n);
```

```text
25
20
0
```

`Each(0)` would not compile: the message names the call, the assumption and the calls in
between. When a caller cannot tell either, it passes the question on to its own callers,
until one shows it. Where nobody is left to ask, the build stops: the program starts there,
or the value comes from a file or a user. An ordinary check settles that, as `if (people > 0)`
does in `Read`. An assumption is shown before the call it is for, so what follows from it is
never used to show it.

The callers show it from the numbers, conditions and lengths they give, and from what the
method's code works out from those. A method that assumes something can be called, but not
used as a value, and an override cannot ask for more than what it overrides. In a library
the assumption is part of the method: programs written in Nemerle have to show it, and
other languages cannot call the method. Give them one that checks and then calls it.

An `assume` about every value of its names, as a `property` is, has no callers to ask. It is shown from the other
claims, wherever they are written, and never from itself.

A `goal` is what the code must reach. It may be broken on the way, and must hold where its
block ends, on every way out of it but an exception:

```nemerle
using Nemerle.Imperative;

Level(wanted : int) : int
{
  mutable level = -1;
  goal { 0 <= level && level <= 10 }
  level = wanted;
  when (level < 0) level = 0;
  when (level > 10) { level = 10; return level }
  level
}

foreach (n in [-3, 4, 40]) System.Console.WriteLine(Level(n));
```

```text
0
4
10
```

At the top level of a file with code of its own, a `goal` is about where that code ends. No proof uses a goal: use a
`property` or a `fact` for something other claims should build on.

A statement the prover cannot read is an error, never skipped. Each of the four may stand in a method, in a class or in a file. `fact`, `property`, `assume` and `goal` stay ordinary names
everywhere else: `fact(5)` is a call.

Without any of the four, the compiler still warns (`N10015`) where code always stops the program
whenever it runs: an index outside its array, a member of `null`, a number that does not fit, a
division by zero, a function that calls itself on every way through. It says nothing about code that
only may stop, nor inside a `try` that handles exceptions; `-nowarn:10015` turns it off.

## Values of several types

This part uses what came before: `when (c) x` runs `x` when `c` holds, and `match` with `is` patterns checks which type
a value has (`| s is string => ...` runs when the value is a `string`, naming it `s`; chapter 4 covers `match` in
full). It can wait until you need it.

### A mutable whose type changes

A `mutable` written without a type can be given a value of another type. That is not dynamic typing: the compiler
follows the code, and after each assignment it knows the one type the value has.

```nemerle
using System.Console;

mutable answer = 42;
WriteLine(answer + 1);
answer = "forty-two";
WriteLine(answer.Length)
```

```text
43
9
```

Where the compiler cannot know which type the value has (after an `if` that changes it on one way only, around a loop,
inside a lambda, which runs whenever it is called), the value has a *set* of types. A use without a check must fit
every type in the set (`WriteLine(value)` takes an `int` and a `string` alike); a check picks the types it handles:

```nemerle
using System.Console;

def describe(n : int) : string
{
  mutable value = n;
  when (n > 10) value = "big";
  match (value)
  {
    | i is int => $"the number $i"
    | s is string => s
  }
}

WriteLine(describe(3));
WriteLine(describe(30))
```

```text
the number 3
big
```

`if (value is string)` is a check too: inside it, `value` is a `string`. A use that does not fit one of the types is
an error, which says which:

```nemerle,fail
def doubled(n : int) : int
{
  mutable value = n;
  when (n > 10) value = "big";
  value * 2
}
System.Console.WriteLine(doubled(3))
```

```text
this does not fit `value' when it is string: `value' is int or string here (int from line 3, string from line 4)
```

The error names the types the value can be at that point and the lines that give it each, and it goes on with the
check to write: `match (value) { | v is int => ... | v is string => ... }`.

The value is stored as its one type where its type never changes. Where it does, it is kept as an object, so a value
type assigned to it (an `int`, a `double`) is boxed. In a loop or a lambda, which may run many times, the compiler
warns (`N10014`, which `-nowarn:10014` turns off): give the value one type, or write `mutable total : object` to say
it is meant to be kept as an object.

A `mutable` with a type written down (`mutable count : int = 0`) keeps that type. One written without a value
(`mutable total;`) is *NotYet* until the code gives it one: reading it where some way to the read has not assigned
it is an error. An `out` argument assigns it.

```nemerle,fail
def total(c : bool) : int
{
  mutable sum;
  when (c) sum = 1;
  sum
}
System.Console.WriteLine(total(true))
```

```text
`sum' is NotYet here
```

### Functions that give several types

When a function's return type is left out and its return points give different types, the result is one of them, like
a mutable whose type changes (above): a caller has those types, and checks it as it would such a value. A use that
fits each type is fine, a `match` picks them, and a use that does not fit one of them is an error:

```nemerle
using System.Console;

Twice(n : int) { n * 2 }
Pick(first : bool) { if (first) "one" else 1 }

def size = Twice(4);
def picked = Pick(System.Environment.GetCommandLineArgs().Length > 99);
WriteLine(size + 1);
WriteLine(picked);
WriteLine(match (picked) { | s is string => s.Length | n is int => n });
WriteLine(Pick(true).Length)
```

```text
9
1
1
3
```

`picked` is `string` or `int`: its argument is known only when the program runs. `Pick(true)` is a `string`: a
call whose constant arguments decide which return point it reaches has that point's type (here its `if` is decided),
so its `Length` needs no check.

```nemerle,fail
Pick(first : bool) { if (first) "one" else 1 }
Show(first : bool) : void { def n : int = Pick(first) * 2; System.Console.WriteLine(n) }
Show(true)
```

```text
this does not fit `Pick(first)' when it is string
```

A recursive call gives the function's own result, so it adds no type of its own. A top-level value bound to such a
result has the function's types too, and the file's functions check it before they use it when it has several.
Other .NET languages see the result as a `Nemerle.Scopes.Content` when it has several types, and its result says
which: `[return: Nemerle.Scopes.ContentTypes(typeof(string), typeof(int))]`. Compiling with `-flow-log` adds a hint at
each return point saying the type it gives, for when a set's types are not the ones expected.

To write that type yourself, in a parameter or a result, name it `content`. A `content` parameter takes a value of
several types (or of one), a `content` result holds whichever value its return point gives, and a `match` or `is` on
one checks the value it holds:

```nemerle
Describe(x : content) : string { match (x) { | s is string => "text " + s | n is int => "number " + n.ToString() | _ => "other" } }
Pick(first : bool) : content { if (first) "one" else 1 }

mutable v = 1;
when (System.Environment.GetCommandLineArgs().Length > 0) v = "two";
System.Console.WriteLine(Describe(v));
System.Console.WriteLine(Describe(Pick(false)));
System.Console.WriteLine(Pick(true) is string)
```

```text
text two
number 1
True
```

A value gets into a `content` only that way, so it is not a type to cast to: `x :> content` and `(content)x` are
errors.
