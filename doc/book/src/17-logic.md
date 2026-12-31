# Logic in Nemerle and Neo-Nemerle

Classic Nemerle expresses decisions with Boolean functions and pattern matching.
Neo-Nemerle keeps those tools and can also track the possible types of a value
through a decision. This chapter starts with logic you can write today and
ends with a proposal for Hoare-style verification built on macros, ownership
and effects.

## Classic Nemerle predicates and guards

A predicate is a function that returns `bool`. Use `!` for negation, `&&` when
both conditions must hold, and `||` when either condition can hold.
With `&&`, a false left operand skips the right operand. With `||`, a true
left operand skips it. Operand order matters when the right operand has side
effects or requires a condition that the left operand checks.

```nemerle
using System.Console;

class Access
{
  public static Label(active : bool, member : bool, admin : bool) : string
  {
    match ((active, member, admin))
    {
      | (false, _, _) => "inactive"
      | (_, m, a) when m || a => "allowed"
      | _ => "denied"
    }
  }
}

WriteLine(Access.Label(false, false, true));
WriteLine(Access.Label(true, false, true));
WriteLine(Access.Label(true, false, false))
```

```text
inactive
allowed
denied
```

A match selects the first arm whose pattern fits and whose guard succeeds.
Here an inactive account reaches the first arm even if it belongs to an
administrator. The final wildcard covers the remaining cases. The predicate
for allowing access alone is `active && (member || admin)`. The match also
gives a reason when access is denied. Classic programs put the class in a
namespace if needed and call it from a `Main` method. The book uses
Neo-Nemerle's [top-level entry point](07-files-and-modules.md#top-level-code)
to call it.

## Neo-Nemerle tracks types through branches

An access check can produce either a numeric account ID or a denial reason.
An unannotated `mutable` can hold values of different types on different paths.
At the join after the conditional, the compiler tracks both possibilities.
Each type pattern then makes its own value available to the matching arm.

```nemerle
using System.Console;

def report(active : bool) : string
{
  mutable result = 42;
  when (!active) result = "inactive";
  match (result)
  {
    | id is int => $"account $id"
    | reason is string => reason
  }
}

WriteLine(report(true));
WriteLine(report(false))
```

```text
account 42
inactive
```

In classic Nemerle, a [variant](04-variants-and-matching.md) can represent
these outcomes explicitly by giving each case a name and a payload.
Variants still fit public APIs where the named cases explain the contract.
For the rules governing flow-sensitive locals and return types, see
[Common concepts](02-common-concepts.md#a-mutable-whose-type-changes).
For policy checks that need to call external services, see
[Effects and handlers](15-effects.md).

## Contract macros in Neo-Nemerle

Neo-Nemerle ships the classic `Nemerle.Assertions` macros. A method's
`requires` condition is checked at entry. An `ensures` condition can refer
to the returned value as `value`. The standard library chapter shows the
[contract macros in use](16-standard-library.md#contracts-requires-ensures-invariant-notnull).

Neo-Nemerle also adds [macro zones](09-macros.md#macro-zones). A provider can
read the grouped tokens inside `<{ provider ... }>`, parse Nemerle expressions
in the caller's environment and generate an AST. This gives a contract
prototype a place to try local notation. An ordinary declaration macro is
enough for method contracts written as attributes. Both forms can generate
runtime checks. Expanded code goes through ordinary type, ownership and effect
checking.

## Hoare logic

A Hoare triple `{P} body {Q}` says that if precondition `P` holds before the
body and the body terminates normally, postcondition `Q` holds afterward.
This is partial correctness. Termination and exceptional exits need separate
obligations. At a call, the caller proves the precondition and can then use the
callee's postcondition on the normal return path.

For a method that increments a counter through an exclusive borrow, the
contract could read as follows. This is proposed notation.

```text
requires counter.Count < Int32.MaxValue
ensures  counter.Count == old(counter.Count) + 1
writes   counter.Count
```

Here `old(counter.Count)` is the integer read at method entry. The bound
keeps the increment within the range of `int`. The `writes` clause describes
the location that may change. Ownership establishes whether the method has
exclusive access, the effect contract describes which effects it may perform,
and the Hoare contract establishes the relationship between the entry and
exit states.

### Runtime contracts

A method signature can end with a contract zone. It comes after the result
type, any borrow-return origins, and any effect formula. Each of those
suffixes is optional. Separate clauses inside the zone with commas. The runtime prototype supports
`requires` on a method with a borrowed result. Checking `ensures` on such a
method still needs a result temporary that preserves the borrow's origins.

```text
Method(parameters) : ReturnType -> [origin] \ {Effect} [requires condition, ensures condition] { body }
```

In a method postcondition, `value` is the result and `old(expr)` captures a primitive,
enum, or string value at entry, after the method's precondition. Each
occurrence evaluates its operand once. A failed assertion throws. The
postcondition checks both a final expression and an explicit normal return.

```nemerle
using Nemerle.Imperative;

class Counter
{
  public mutable Count : int;

  public Increment(early : bool) : int
    [requires Count < System.Int32.MaxValue,
     writes this.Count,
     ensures Count == old(Count) + 1 && value == Count]
  {
    Count = Count + 1;
    when (early) return Count;
    Count
  }
}

def counter = Counter();
System.Console.WriteLine(counter.Increment(true));
System.Console.WriteLine(counter.Increment(false));
```
```text
1
2
```

These checks evaluate the contract on each call. A failed precondition
ends the contract before snapshots are captured. A throw from the method body
does not run the postcondition. Use this prototype for synchronous methods.
An assertion failure contributes the ordinary `Throw` effect. Static
proof is a separate step. Normal compilation records preconditions,
postconditions, and declared write paths in the assembly. It emits the
runtime checks and rejects direct typed writes to receiver or parameter
storage outside a declared footprint. Call effects, affine checks, and
verified call summaries account for further constraints.

A `writes` clause declares a storage path such as `this.Count` or
`counter.Count`. Use a separate clause for each path.

```nemerle,fail
class Counter
{
  public mutable Count : int;
  public mutable Other : int;

  public Reset() : void [writes this.Count]
  { Other = 0; }
}
```
```text
assignment to this.Other is outside the declared writes footprint
```

An object may be read to obtain a scalar snapshot, but capturing the whole
object would only retain an alias to mutable state.

```nemerle,fail
using Nemerle.Assertions;

class Box
{
  public mutable Number : int;

  public static Check(box : Box) : bool
    ensures old(box) == box
  { true }
}
```
```text
old(...) requires a primitive, enum, or string value.
```

A contract zone can follow an explicit effect formula. An empty formula
rejects this contract because the generated
assertion can throw. Building the assertion exception also contributes
`IO` under the current CLR call rules.

```nemerle,fail
class Contract
{
  public static Positive(x : int) : int \ {} [ensures value > 0]
  { x }
}
```
```text
the declared effect formula {} does not match inferred {IO, Throw}
```

### Loop invariants

Place an invariant zone between the loop header and its body. A `while`
checks the invariant before each condition test, including the first one.
A `for` checks it after initialization and after each update, before testing
the condition again. A `continue` follows that same path. A `break`, return,
or exception exits the loop directly.

```nemerle
mutable total = 0;
for (mutable i = 0; i < 3; i = i + 1)
  [invariant i >= 0 && i <= 3, invariant total == i]
{
  total = total + 1;
}
System.Console.WriteLine(total);
```
```text
3
```

### Checked scalar subtypes

An `int` or `long` subtype can declare an inclusive range or an invariant.
A `bool` subtype can declare an invariant. An invariant names the candidate
`value` and can use integer and Boolean literals and scalar operators.
Conversion into the subtype checks the constraint. Conversion back exposes
the base value, and arithmetic on numeric subtypes uses the base integer type.

```nemerle
subtype Percent : int [range 0 .. 100];
subtype Even : int [invariant value % 2 == 0];
subtype PositiveOdd : int [invariant value > 0 && value % 2 == 1, default 1];

Increase(level : Percent) : Percent { level.Value + 1 }

def level : Percent = 41;
def increased : int = Increase(level);
System.Console.WriteLine(increased);
System.Console.WriteLine(default(PositiveOdd).Value);
```
```text
42
1
```

A range subtype defaults to its lower bound. An invariant subtype defaults to
zero for integers and `false` for Booleans unless it names an explicit default. Its type
initializer validates that value using the same invariant. Dynamic conversions outside the constraint
throw `ArgumentOutOfRangeException`.

Strings and enum values can also carry checked subtypes. A string invariant
can compare literals or use `value.Length`. A string subtype rejects null
before evaluating the invariant. Its default is the empty string unless
the declaration supplies a different literal.

An enum invariant lists allowed members by comparing `value` with named
members of the base enum. A default member may be written explicitly. If
omitted, the base enum's zero value must satisfy the invariant.

```nemerle
enum Color { | Red | Green | Blue }
subtype SignalColor : Color
  [invariant value == Color.Green || value == Color.Blue, default Color.Green];
subtype ShortText : string [invariant value.Length <= 4];

def color : SignalColor = Color.Blue;
def message : ShortText = "go";
System.Console.WriteLine(color.Value);
System.Console.WriteLine(message.Value);
```
```text
Blue
go
```

The compiler diagnoses an out-of-range integer literal at the conversion
site.

```nemerle,fail
subtype Percent : int [range 0 .. 100];
Accept(level : Percent) : void { _ = level; }
Accept(101);
```
```text
integer literal 101 is outside the inclusive range [0, 100] of Percent
```

A checked subtype is represented by its own CLR value type. Its `Value`
property returns the base value, and C# can use the generated implicit
conversions. Entering a subtype can throw and must be allowed by the caller's
effect formula. The verifier still needs rules for
relationships between different constrained types and for discharging checks
from known preconditions.

### Proof reports and library summaries

`ncc -prove:DIR` proves every method with an `ensures`, and every fact and
property, and writes three reports: plain text, Markdown and Lean. A method
with a contract must also show that nothing in it stops the program with an
exception and that what each call requires holds. The plain-text report gives
each proof in words. What is not proved is a compile error, with values that
break it when there are some. Lean is optional: `lean DIR/proof.lean` checks
the same statements independently. `-prove-library` also says in the DLL what
was proved, and prints the DLL's pin. A caller that passes
`-verified-library:DLL=SHA256` can then rely on it without the source.
See `samples/counter_proof.md` for commands and
examples.
