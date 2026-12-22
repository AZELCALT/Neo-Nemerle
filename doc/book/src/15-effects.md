# Effects and handlers

An effect describes what evaluating code does besides producing its result.
Nemerle infers effects when you omit annotations. Add a contract when a boundary
matters: a calculation that must stay pure, a callback that must not perform IO,
or a library function whose effects callers need to know.

Effects preserve ordinary eager evaluation. They do not make functions lazy,
freeze their inputs, or turn several mutable accesses into one atomic operation.
Snapshots, ownership policies and synchronization address those separate jobs.

## Pure calculations and effectful calls

Write a named function's contract after its return type:

```nemerle
Next(value:int):int \ {} { value+1 }

Report(value:int):void \ IO
{
  System.Console.WriteLine(Next(value));
}

Report(41);
```

```text
42
```

The effect follows a `\`: one name (`\ IO`), a set (`\ {IO, State}`), or a formula
(`\ Work - State`, see [named masks](#named-masks-and-set-formulas)). `\ {}` is the empty
set: `Next` computes a value without tracked side effects, and `Report` performs IO. Without the annotations, the compiler
infers those summaries from their bodies and calls, including recursive calls.

A function without an annotation may do anything. The compiler is strict only where
you write an effect. Local functions, lambdas and `async` functions take one too, in the
same place:

```nemerle
Total(prices : array[int]) : int
{
  mutable sum = 0;
  def add(price : int) : void \ State { sum += price }
  def half = fun (price : int) : int \ {} { price / 2 };

  foreach (price in prices) add(half(price));
  sum
}
System.Console.WriteLine(Total(array[20, 64]));
```

```text
42
```

`add` changes a variable of the function around it, so it has `State`. That variable is
`Total`'s own, so `Total` itself gets no effect from it. It would if a closure that may be
kept changed it. An `async` function has `IO`, since it waits through the .NET task runtime.

The built-in effect names are:

| Effect | What contributes it |
| --- | --- |
| `IO` | Opaque ordinary CLR calls, including console output. A particular CLR implementation being pure does not establish a Nemerle purity contract. |
| `State` | Mutable storage accesses, including mutable arrays and by-reference storage. |
| `Throw` | Explicit throws. Catching every exception removes the protected body's escaping throw effect; a typed catch does not necessarily catch every exception. |
| `Any` | The whole effect universe, including effects declared by other assemblies. |

A named method's explicit annotation must match its inferred effects. Declaring
extra IO on a pure body is a mismatch too. An override may have fewer effects
than its inherited interface or virtual-method contract. An unannotated open
virtual declaration makes no purity promise about future implementations.

This definition fails because console output contributes IO:

```nemerle,fail
Answer():int \ {}
{
  System.Console.WriteLine("calculating");
  42
}
```

```text
declared effect
```

The diagnostic identifies the mismatch and the operations contributing effects.
Removing an annotation asks for inference; it does not remove the effects.

## Local mutation in a region

A `region { ... }` block can use a fresh scratch array internally while its
caller sees a pure computation. The compiler checks that the array stays in
the region and discharges the state effect of its recognized accesses.

```nemerle
Answer():int \ {}
{
  region {
    def scratch = array[41];
    scratch[0] += 1;
    scratch[0]
  }
}
System.Console.WriteLine(Answer());
```

```text
42
```

Bind a fresh array directly inside the region. Read or write its elements, in
loops and branches too, and return computed values. Returning the array itself,
capturing it in a closure, or passing its storage by reference is an error.
Access to external storage and ordinary IO and throw effects still count.
The CLR manages the array's memory as usual.

A call that can leave the region to an effect handler keeps the region's state
effect, as the handler could resume it more than once: calling a function value,
a function without a written effect, or one whose written effect has more than
`IO`, `State` and `Throw`. A CLR method that is given no function counts as `IO`
only, so a region can print.

Use `region name { ... }` to name a region and `array[...] @ name` to
associate an allocation with it. Leave a space after `@` and bind the fresh
array directly to a local.
Within a named block, an ordinary array allocation keeps its ordinary
`State` effect. Nested scopes can use an enclosing region's name. Reusing
a name inside a nested region selects the inner region.

```nemerle
Answer():int \ {}
{
  region scratch {
    def values = array[41] @ scratch;
    values[0] += 1;
    values[0]
  }
}
System.Console.WriteLine(Answer());
```

```text
42
```

Pass the array to a helper with a region-qualified parameter. The name
`r` in the signature stands for the caller's region. If several
parameters use `r`, their arguments must come from the same region.

```nemerle
Bump(values:RegionArray[int,r]):void { values[0] += 1; }

Answer():int \ {}
{
  region scratch {
    def values = array[41] @ scratch;
    Bump(values);
    values[0]
  }
}
System.Console.WriteLine(Answer());
```

```text
42
```

The compiler checks the helper's direct reads and writes and rejects access
that could retain the array or reach outside its region. The caller can
discharge the helper's `State` effect when that region closes. The helper
uses an ordinary CLR array parameter.

A helper can also allocate in the caller's region and return the array. Its
result type names the region, and the caller says which region it means:

```nemerle
Copy(values:RegionArray[int,r], count:int):RegionArray[int,r] \ State(r)
{
  def copy = array(count) @ r;
  for (mutable i = 0; i < count; i++)
    copy[i] = values[i];
  copy
}

Answer():int \ {}
{
  region scratch {
    def values = array[40, 2] @ scratch;
    def copy = Copy(values, 2) @ scratch;
    values[0] = 0;
    copy[0] + copy[1]
  }
}
System.Console.WriteLine(Answer());
```

```text
42
```

Bind the returned array directly to a local, as any other allocation.

`State(r)` is an effect of its own: the state of the caller's region, and only
that. `r` has to be a region of the signature. A helper may do other work too,
and its caller's region ends only `State(r)`; the rest stays its effect:

```nemerle
Log(values:RegionArray[int,r]):void \ {State(r), IO}
{
  values[0] += 1;
  System.Console.WriteLine(values[0]);
}

Answer():int \ IO
{
  region scratch {
    def values = array[41] @ scratch;
    Log(values);
    values[0]
  }
}
System.Console.WriteLine(Answer());
```

```text
42
42
```

A helper may have up to four regions, each with its own effect. A region that
closes ends only its own:

```nemerle
Copy(from:RegionArray[int,q], into:RegionArray[int,r]):void \ {State(q), State(r)}
{
  into[0] = from[0];
}

Answer():int \ {}
{
  region outer {
    def kept = array[42] @ outer;
    region inner {
      def scratch = array(1) @ inner;
      Copy(kept, scratch);
      scratch[0]
    }
  }
}
System.Console.WriteLine(Answer());
```

```text
42
```

`\ State` does not cover `State(r)`, and `\ State(r)` allows no other state. A
helper may call other helpers with its region's storage. It keeps that storage to
itself: storing it, giving it to another call, or capturing it is an error.

Regions hold arrays of any element. A field of a struct element (`a[i].X`) is the
region's; what a reference element points to is not. `@` works in loops and in
local functions that are only called; each pass allocates fresh storage:

```nemerle
[Record] struct Point { public mutable X:int; public mutable Y:int; }

Sum(n:int):int \ {}
{
  region scratch {
    mutable total = 0;
    for (mutable i = 0; i < n; i++)
    {
      def points : array[Point] = array(2) @ scratch;
      points[0].X = i;
      points[1].Y += i;
      total += points[0].X + points[1].Y;
    }
    total
  }
}
System.Console.WriteLine(Sum(4));
```

```text
12
```

A lambda, or a local function used as a value, cannot allocate in a region
outside its own body. A method call on a struct element (`a[i].Bump()`) gives the
element's storage away and is an error.

An object of any class can be region storage too. Storage is tagged with its
region: a `def` or `mutable` of the region that is given it, and what is read out
of region storage that region storage was put in, are the region's as well. They go
only to the region's places: element and field access, a method call on them, a
helper's region parameter, and the region's other storage. Returning them, storing
them outside, giving them to another call or capturing them is an error.

The compiler checks each constructor and method of our classes and structs. If one
uses `this` only for its own fields and its object's other checked methods, and
touches no other state, the object's state is its region's: its fields, its
constructor and those methods count as `State(r)`, which the region ends. The
check is kept in the compiled library, so other Nemerle code can rely on it:

```nemerle
class Counter
{
  mutable count:int;
  public Bump():void { count++; }
  public Twice():void { Bump(); Bump(); }
  public Count():int { count }
}

Answer():int \ {}
{
  region scratch {
    def counter = Counter() @ scratch;
    counter.Twice();
    counter.Count()
  }
}
System.Console.WriteLine(Answer());
```

```text
2
```

A method that touches anything else, makes a closure of its object, or can be
overridden keeps its own effects, and so does a call on storage read out of other
storage (`all[0].Bump()` for objects; struct elements, `points[0].Move()`, are
checked). A class from C# or another .NET library keeps its own effects, `IO`.

## Effects belong to callable types too

`int -> int` describes arguments and results. Add a qualification to constrain
what invoking that callable may do:

```nemerle
Apply(f:(int -> int \ {}), value:int):int \ {}
{
  f(value)
}

System.Console.WriteLine(Apply(x => x+1, 41));
```

```text
42
```

The parentheses put the qualification on the callback type. The second
`\ {}` describes `Apply` itself. Supplying an IO callback is rejected:

```nemerle,fail
Apply(f:(int -> int \ {}), value:int):int { f(value) }
System.Console.WriteLine(Apply(x => { System.Console.WriteLine(x); x+1 }, 41));
```

```text
callable effect
```

A callback qualification is an allowed effect bound: a pure callback can be
passed to a parameter allowing IO. The body of a helper is checked against that
parameter's declared bound, so it cannot promise purity while invoking an
arbitrary IO-qualified argument.

Creating a callable and invoking it are separate operations:

```nemerle
Make():(int -> int \ IO) \ {}
{
  x => { System.Console.WriteLine(x); x+1 }
}

def next=Make();
System.Console.WriteLine(next(41));
```

```text
41
42
```

The factory performs no IO while creating the closure. The returned callable
does IO when invoked. Qualifications are checked through assignments, returns,
supported generic storage and compiled Nemerle library contracts. They are not
just comments on a lambda's declaration.

## Named masks and set formulas

Name a reusable set with `effect Name { formula }`:

```nemerle
effect Logging { IO }
effect Work { Logging + State }

Report():void \ Work - State
{
  System.Console.WriteLine(42);
}

Report();
```

```text
42
```

| Formula | Meaning |
| --- | --- |
| `IO, State` or `IO + State` | Union: either effect may occur. |
| `A & B` | Intersection. |
| `A - B` | Effects in `A` excluding those in `B`. |
| `~A` | Complement in the effect universe. |
| `Any - IO` | Every effect except IO. |

Parentheses group formulas. Masks can refer to other masks, so a broader mask
can collect narrower ones; cycles are errors. `public effect` exports a name
from a library. Compiled method contracts retain expanded formulas even when
the mask's dependencies are private.

A mask names a set. It does not handle an operation or suppress an actual side
effect. For example, naming `Any - IO` does not make console output pure.

## Declaring and performing an operation

An operation declaration uses signatures inside the effect body:

```nemerle
effect Ask { def ask():int; }

Read():int { perform Ask.ask() }
Next():int { Read()+1 }

Answer():int \ {}
{
  handle { Next() }
  with { Ask.ask(resume) => resume(41) }
}

System.Console.WriteLine(Answer());
```

```text
42
```

`Read` requires the `Ask` effect. `Next` inherits that requirement through its
call, without rewriting the function into callbacks. `perform` requests the
operation; it does not choose its implementation. The enclosing handler
supplies the implementation and removes the handled operation effect from its
body's escaping effects.

When `Ask.ask()` is reached, the computation suspends. The clause receives
`resume`, which accepts the operation's result: here an `int`. `resume(41)`
continues from the request, so `Read` yields 41, `Next` adds one, and the handled
body yields 42. The handler is deep: subsequent matching operations reached by
that resumed computation use the handler again.

Operation parameters precede the resumption parameter:

```nemerle
effect ReadValue { def value(seed:int):int; }

Answer():int \ {}
{
  handle { perform ReadValue.value(40)+1 }
  with { ReadValue.value(seed, resume) => resume(seed+1) }
}

System.Console.WriteLine(Answer());
```

```text
42
```

Provide a clause for each operation of the handled effect. A clause's own
effects still count. Handling `Ask` does not hide console output performed by
its clause. Operations performed by a clause are handled by enclosing handlers;
resuming the suspended body re-enters the deep handler.

## Calls through interfaces and base classes

A handler also surrounds operations performed by the implementation selected
through an interface or virtual method:

```nemerle
effect Ask { def ask():int; }
interface Reader { Read():int \ Ask; }
class Derived : Reader
{
  public Read():int { perform Ask.ask()+40 }
}
ReadThrough(value:Reader):int { value.Read() }

System.Console.WriteLine(
  handle { ReadThrough(Derived()) }
  with { Ask.ask(resume) => resume(2) });
```

```text
42
```

The same rule applies to abstract base methods and overrides. An implementation
may use fewer effects than its inherited contract. Leaving the override
unannotated inherits that allowance; writing an explicit formula still checks
that formula against its body. Nemerle libraries preserve the dispatch contract
for separately compiled implementations. C# entry points still need the ordinary
wrappers described below.

## Resuming more than once, or not at all

A resumption can run the rest of the computation more than once:

```nemerle
effect Ask { def ask():int; }

Answer():int \ {}
{
  handle { perform Ask.ask()+1 }
  with { Ask.ask(resume) => resume(1)+resume(2) }
}

System.Console.WriteLine(Answer());
```

```text
5
```

The first continuation produces 2; the second produces 3. The clause adds those
results. This copies continuation control state, not the outside world: IO and
access to explicitly shared mutable cells can happen again on each branch.

### Owned values and `resume[Owner]`

A value that is still owned at a `perform` belongs to the rest of the computation, as
it does to a closure that captures it. So the handler owns `resume`. A live
shared or exclusive borrow also requires `resume[Owner]`. This lets the handler
resume once within the call while the loan is still valid:

```nemerle
rule Owner { owned; }
effect Ask { def ask():int; }

class File : System.IDisposable
{
  public Read(n : int) : int { System.Console.WriteLine("read"); n }
  public Dispose() : void { System.Console.WriteLine("closed"); }
}

Work() : int
{
  let file[Owner] : File = File();
  def n = perform Ask.ask();
  file.Read(n)
}

System.Console.WriteLine(handle { Work() } with { Ask.ask(resume[Owner]) => resume(42) });
System.Console.WriteLine(handle { Work() } with { Ask.ask(resume[Owner]) => 0 });
```

```text
read
closed
42
closed
0
```

Calling an owned `resume` uses it up: a second call on the same path, a call in a loop,
or keeping it for later is an error. When it is never called, the value is cleaned up.
With a plain `resume`, which may be called many times, a value held across the operation
is an error. The compiler follows this through calls and libraries. When a method
implements an interface or overrides a method in the same compilation, the compiler
can publish its one-shot requirement on the declared effect in the shared method
slot. Callers through that slot use `resume[Owner]` for that effect, including when
they reference the slot from a DLL. A later implementation must fit the published
requirement. A function value that leaves an effect with a live owner or borrow
is still rejected. All operations of one effect that a handler answers are owned together.

An `async` function or an iterator handles the effects of its body itself; it cannot leave
them to its caller.

A clause may return without calling `resume`, abandoning the remaining body:

```nemerle
effect Ask { def ask():int; }

Answer():int
{
  handle { perform Ask.ask()+System.Int32.Parse("not a number") }
  with { Ask.ask(resume) => 42 }
}

System.Console.WriteLine(Answer());
```

```text
42
```

The parse call is never reached. Cleanup for an abandoned branch still runs;
resumed branches have their own cleanup activations. A handler is not an
exception catch block: its clause decides whether and how to continue the
suspended source computation.

## Handlers in async functions and iterators

A handled body can contain `await` or `yield`. Awaiting preserves its active
handlers and the rest of the computation. Each multishot resumption continues
through its own remaining awaits:

```nemerle
effect Ask { def ask():int; }

async Answer():System.Threading.Tasks.Task[int]
{
  handle {
    def value=perform Ask.ask();
    await System.Threading.Tasks.Task.Yield();
    value+1
  }
  with { Ask.ask(resume) => resume(1)+resume(2) }
}

System.Console.WriteLine(Answer().GetAwaiter().GetResult());
```

```text
5
```

The first resumption finishes with `2`, and the second with `3`. An await whose
operation is already complete proceeds directly. Exceptions still follow the
surrounding `catch` and `finally` rules.

In an iterator, `yield` delivers an item to its caller while retaining the
handler continuation. The next `MoveNext` continues that computation. Disposing
the iterator runs pending cleanup. Async streams can mix items and awaits;
use `DisposeAsync` when ending enumeration early. These rules apply to both
compiled source and scripts. Public CLR entry points still need to resolve
their algebraic effects within the boundary described below.

## Keeping a resumption

A handler can save its resumption and call it after the original handler clause
returns. Each invocation reinstates the handled continuation:

```nemerle
effect Ask { def ask():int; }

Run():void
{
  mutable saved:int->int=value=>value;
  _=handle { perform Ask.ask()+1 }
    with { Ask.ask(resume)=>{ saved=resume; 0; } };
  System.Console.WriteLine(saved(41));
  System.Console.WriteLine(saved(42));
}
Run();
```

```text
42
43
```

The clause initially returns `0`, abandoning that invocation's branch. Saving
`resume` keeps the continuation available for later calls. A saved resumption
retains the handled region; operations outside that region use the handlers
active at its new call site. Forwarding it through a Nemerle helper preserves
that behavior.

Resuming does not copy shared user cells or permit duplication of live affine
bindings. The compiler checks those ownership boundaries separately. General
returned function values and their library boundaries still have the validation
limits listed below.

## Libraries and C# callers

Nemerle libraries preserve effect requirements for Nemerle callers. For C#,
expose an ordinary wrapper that handles the operations and returns an ordinary
CLR result:

```nemerle,lib=book_effects
// file: book_effects.n
public effect Ask { def ask():int; }
public Read():int { perform Ask.ask()+1 }

public Answer():int \ {}
{
  handle { Read() }
  with { Ask.ask(resume) => resume(41) }
}
```

```nemerle
// ncc: -r:{chapter}/book_effects.dll
using book_effects;
System.Console.WriteLine(Answer());
```

```text
42
```

C# calls the wrapper as a normal static method:

```csharp
System.Console.WriteLine(book_effects.Answer());
```

Direct calls to unresolved effectful entries such as `book_effects.Read()` are
marked as requiring Nemerle effect support and rejected by C#. The wrapper
resolves that requirement; no CLR frame has to be captured or replayed. A named
effect mask, a source handler, and a C#-callable wrapper are three different
things even when a library uses all three.

A checked wrapper that returns ordinary data after handling its operations can
also be called from a constructor or a function with native `ref`/`out`
parameters. Its own native calls retain CLR aliasing: passing the same variable
to two `ref` parameters still selects the same storage. A named empty mask or a
closed mask containing ordinary effects such as `IO` can establish this boundary;
an unknown callback row cannot. A function returning an effectful callable must
preserve that callable's transport and still needs an appropriate C# wrapper.

## Current boundaries

The source/script paths above, deep calls through separate libraries, and
ordinary C# wrappers have execution checks. Saved multishot resumptions and
forwarding through helpers pass in source and scripts. Arithmetic, captured-local
and native-recursive functions, effectful function values with zero, one or two
arguments and void results, returned closures, instance receivers and generic
closures have execution checks. Generic callable DLL consumers also pass with
the producer source removed; C# can call a closed handler wrapper and rejects
an unmasked effectful factory.

Resumable virtual, interface and abstract calls pass in source and scripts,
through DLLs with producer source removed, and with implementations compiled
separately from their contract DLLs. Those checks include multilevel overrides,
generic methods and base classes, pure implementations, and rejection of missing
members. Handler bodies containing awaits and yields have source/script checks
for multishot resumes, completed and failed awaits, cleanup, mixed async streams,
and early disposal.

A Nemerle handler can call a resumable function with `ref` or `out` parameters
when the compiler can retain the selected storage. Supported locations include
captured locals, fields, and array elements. The compiler saves the receiver
and indices once. Resuming the operation accesses that same location, including
when two arguments refer to it or a handler resumes more than once. Ordinary
CLR `ref` and `out` calls also work inside handlers.

A raw CLR by-reference parameter, a stack-only value, and a struct receiver's
`this` cannot be captured for later resumption. For C# callers, provide an
ordinary wrapper that resolves the effects before returning. Resumable
construction remains unfinished. Ordinary constructors can call such wrappers.

A function given to compiled code, such as `List.ForEach` or `Array.Sort`, is
called by that code as a plain function. The compiled frame cannot be suspended
or resumed, so an operation performed inside the function cannot reach a
handler outside the call. The compiler reports it at the call, and the handler
then belongs inside the function. The array combinators of `Nemerle.Collections`
(`ForAll`, `Exists`, `Map`, `Fold`, `FoldI`, `Iter`, `IterI`) are compiled code
too. Their effects are exactly those of the function they are given: with a
pure function, the call is pure, not `IO`.

See [the facilities status](14-language-facilities.md) for the current validation
record. These boundaries do not require annotations on every ordinary function:
inference remains the default.
