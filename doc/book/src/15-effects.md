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
Next(value:int):int \ effect{} { value+1 }

Report(value:int):void \ effect{IO}
{
  System.Console.WriteLine(Next(value));
}

Report(41);
```

```text
42
```

`effect{}` is the empty set of tracked effects. `Next` computes a value without
tracked side effects; `Report` performs IO. Without the annotations, the compiler
infers those summaries from their bodies and calls, including recursive calls.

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
Answer():int \ effect{}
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

## Effects belong to callable types too

`int -> int` describes arguments and results. Add a qualification to constrain
what invoking that callable may do:

```nemerle
Apply(f:(int -> int \ effect{}), value:int):int \ effect{}
{
  f(value)
}

System.Console.WriteLine(Apply(x => x+1, 41));
```

```text
42
```

The parentheses put the qualification on the callback type. The second
`\ effect{}` describes `Apply` itself. Supplying an IO callback is rejected:

```nemerle,fail
Apply(f:(int -> int \ effect{}), value:int):int { f(value) }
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
Make():(int -> int \ effect{IO}) \ effect{}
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

Report():void \ effect{Work - State}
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

Answer():int \ effect{}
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

Answer():int \ effect{}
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

## Resuming more than once, or not at all

A resumption can run the rest of the computation more than once:

```nemerle
effect Ask { def ask():int; }

Answer():int \ effect{}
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
Live affine or exclusive bindings cannot be duplicated by a multishot
continuation; ownership checking rejects such captures.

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

## Libraries and C# callers

Nemerle libraries preserve effect requirements for Nemerle callers. For C#,
expose an ordinary wrapper that handles the operations and returns an ordinary
CLR result:

```nemerle,lib=book_effects
// file: book_effects.n
public effect Ask { def ask():int; }
public Read():int { perform Ask.ask()+1 }

public Answer():int \ effect{}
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

## Current boundaries

The source/script paths above, deep calls through separate libraries, and
ordinary C# wrappers have execution checks. Escaping resumptions and resumable
local functions still need their callable escape contracts. Resumable
construction, ref/out signatures and broader virtual/async/iterator dispatch
have additional implementation or validation work. Ordinary CLR ref/out calls
are separately supported; this restriction concerns retaining a resumable
computation across such a boundary.

See [the facilities status](14-language-facilities.md) for the current validation
record. These boundaries do not require annotations on every ordinary function:
inference remains the default.
