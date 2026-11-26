# Functions as values

Functions are values: they can be stored, passed and returned. The type of a function from `int` to `string` is
written `int -> string`; a function of two ints is `int * int -> int`.

## Writing a function value

There are three ways to write one inline:

```nemerle
using System.Console;

def add = fun (a : int, b : int) { a + b };   // fun, as in ML
def triple = x => x * 3;                       // a lambda arrow
def plusOne = _ + 1;                           // partial application
WriteLine($"$(add(2, 3)) $(triple(5)) $(plusOne(9))")
```

```text
5 15 10
```

`_` stands for "the argument": `_ + 1` means `x => x + 1`. It applies to the nearest operator or call only, so
`_ % 2 == 0` is not a predicate. Write `x => x % 2 == 0` for that.

## Passing functions

```nemerle
using System.Console;

ApplyTwice(f : int -> int, x : int) : int { f(f(x)) }
Compose(f : int -> int, g : int -> int) : int -> int { x => g(f(x)) }

WriteLine(ApplyTwice(_ * 2, 5));
def incThenSquare = Compose(_ + 1, x => x * x);
WriteLine(incThenSquare(4));
WriteLine(["a", "bb", "ccc"].Map(_.Length))
```

```text
20
25
[1, 2, 3]
```

`_.Length` is a partial application too: "take the argument's `Length`".

A function can also be passed by its name. One with several overloads, like `WriteLine`, works too: the type of the
parameter picks the overload:

```nemerle
using System.Console;

ApplyTwice(f : int -> int, x : int) : int { f(f(x)) }
Double(x : int) : int { x * 2 }

WriteLine(ApplyTwice(Double, 5));
def names = ["ada", "alan"];
names.Iter(WriteLine)
```

```text
20
ada
alan
```

## Closures

A function value captures the variables around it, mutable ones included:

```nemerle
using System.Console;

MakeCounter() : void -> int
{
  mutable count = 0;
  fun () { count++; count }
}

def next = MakeCounter();
_ = next();
_ = next();
WriteLine(next())
```

```text
3
```

`void -> int` is the type of a function that takes nothing and gives an `int`. `_ = expression` discards a value on
purpose. Nemerle warns when a non-`void` value is silently dropped.

## Generic functions

Type parameters go in square brackets after the name. A `where` clause constrains them:

```nemerle
using System.Console;

Twice[T](f : T -> T, x : T) : T { f(f(x)) }

Largest[T](items : list[T]) : T where T : System.IComparable[T]
{
  items.FoldLeft(items.Head, (x, best) => if (x.CompareTo(best) > 0) x else best)
}

WriteLine(Twice(s => s + "!", "hey"));
WriteLine(Largest([3, 17, 5]));
WriteLine(Largest(["pear", "apple", "zebra"]))
```

```text
hey!!
17
zebra
```

## Extension methods

A function whose first parameter is marked `this` is an extension method: it is called on a value with the extension
dot `.:`, which says plainly that it is not a member of that type:

```nemerle
using System.Console;

Doubled(this n : int) : int { n * 2 }
Shout(this s : string) : string { s.ToUpper() + "!" }

WriteLine(21.:Doubled());
WriteLine("hello".:Shout())
```

```text
42
HELLO!
```

An extension method can be generic, and one declared in another file comes with a `using` of that file:

```nemerle
// file: util/text.n
public Shout(this s : string) : string { s.ToUpper() + "!" }
public Second[T](this items : list[T]) : T { items.Tail.Head }

// file: main.n
using System.Console;
using util.text;

WriteLine("hello".:Shout());
WriteLine([1, 2, 3].:Second())
```

```text
HELLO!
2
```

An extension method is a function: it reads the object through its public members and adds nothing to it. To give a
type of your program new fields, properties or interfaces, `extend` it (chapter 7). For C#, an extension method is a
static method of its file's class, `util.text.Shout`, and C# calls it as an extension too. A plain `.` does not reach
it (`"hello".Shout()` is an error that points to `.:`); the plain call `Shout("hello")` does.

### Extension blocks

`extension (recv : T) { … }` groups functions over a receiver type. Each becomes a plain function with the receiver
prepended, and you call it as an ordinary function — not through a dot, because an extension is not a member of the
type:

```nemerle
using System.Console;

extension (s : string) {
  Shout() : string { s.ToUpper() + "!" }
  Twice() : int { s.Length * 2 }
}

WriteLine(Shout("hello"));
WriteLine(Twice("hello"))
```

```text
HELLO!
10
```

`Shout(x)`, never `x.Shout()`: the call says plainly that `Shout` is a function taking `x`, so its meaning never
depends on which files happen to be imported. (The `this`-parameter form above is the C#-compatible extension method,
reached with `.:` for interop.)

## Default and named arguments

```nemerle
using System.Console;

Greet(name : string, greeting : string = "Hello", punctuation : string = "!") : string
{
  greeting + ", " + name + punctuation
}

WriteLine(Greet("ada"));
WriteLine(Greet("ada", punctuation = "?"))
```

```text
Hello, ada!
Hello, ada?
```

## Effect contracts

An effect contract states what a named method does beyond computing its result.
Write it after the return type:

```nemerle
Next(n : int) : int \ effect{} { n + 1 }
Apply(f : int -> int, n : int) : int { f(n) }

Report(n : int) : void \ effect{IO}
{
  System.Console.WriteLine(Apply(Next, n));
}

Report(41);
```

```text
42
```

The empty set means no tracked effects. `IO` covers ordinary CLR calls whose
effects are opaque to Nemerle. `State` records mutable storage accesses,
including mutable arrays and by-reference values. `Throw` records explicit
throws; catching every exception removes that effect from the protected body.
The compiler follows calls, including recursive calls and contracts from
compiled Nemerle libraries. Diagnostics name the inferred effects and point to
operations that contribute effects forbidden by the declaration.

Annotations are optional: the compiler infers summaries when none are written.
Callable arguments retain their effects through helpers such as `Apply`, local
functions, recursion, and compiled library contracts. Conversion to a CLR
delegate preserves the callback's inferred effects too.

For a source function that returns a callable, creating the callable and calling
it have separate effects. The compiler follows the returned callable through
immutable bindings and specializes callbacks captured from the factory's
arguments.

```nemerle
Make() : int -> int \ effect{} { x => x + 1 }
Answer() : int \ effect{}
{
  def next = Make();
  next(41)
}
System.Console.WriteLine(Answer());
```

```text
42
```

A factory can likewise return an IO closure without performing IO during
creation. Calling that closure contributes IO. Compiled Nemerle libraries
publish a separate contract for invoking a returned callable, including effects
captured from factory callbacks and callbacks supplied during invocation. The
CLR function/delegate signature stays the same. Missing contracts, recursive
factory-result inference, and shapes beyond the inferred contract receive
conservative effects.

A named method's explicit annotation must match its inferred effects exactly;
adding `IO` to a pure body is also a mismatch. An implementation can have fewer
effects than an inherited interface or virtual-method contract. An unannotated
overridable declaration makes no promise about future implementations.

Effects form sets. A comma or `+` forms a union, `&` an intersection, `-` a
difference, and `~` a complement. Parentheses group formulas; `Any` includes
effects outside the current assembly too. For example, `IO + State` describes
both kinds of effect, whereas `Any - IO` excludes IO. An opaque CLR call still
has IO effects even when its particular implementation happens to be pure.

Name a formula with `effect Name { ... }`. A named mask can build on other
masks, and the compiler rejects cycles. The name follows ordinary type
visibility; use `public effect` to export the mask from a library. Callers
checking a compiled method receive its expanded formula, so the library can
keep the mask's dependencies private.

```nemerle
effect Logging { IO }
effect Work { Logging + State }

Report() : void \ effect{Work - State}
{
  System.Console.WriteLine(42);
}

Report();
```

```text
42
```

These contracts preserve ordinary eager evaluation. Continue with
[Effects and handlers](15-effects.md) for qualified callable types, operation
declarations, `perform`, deep and multishot handlers, and C# library wrappers.
The [facilities status chapter](14-language-facilities.md) records completed
checks and the boundaries still unfinished.

## Iterators

A function that returns `IEnumerable[T]` (or `IEnumerator[T]`) and has `yield` in it is an *iterator*: each `yield x`
gives the next item, and the code runs only as the items are asked for, from the start for each enumeration. A lambda
or local function is one the same way, when it states that type.

```nemerle
using System.Collections.Generic;
using System.Console;

Squares(limit : int) : IEnumerable[int]
{
  for (mutable i = 1; i <= limit; i++) yield i * i
}

def evens = fun (limit : int) : IEnumerable[int] { for (mutable i = 0; i <= limit; i += 2) yield i };
WriteLine($[x | x in Squares(4)]);
WriteLine($[x | x in evens(6)])
```

```text
[1, 4, 9, 16]
[0, 2, 4, 6]
```
