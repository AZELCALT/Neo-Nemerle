# The standard library and macros

Classic Nemerle shipped a standard library (`Nemerle.dll`) and a set of standard macros (`Nemerle.Macros.dll`) next to
the compiler. Both are here, and this chapter is their reference: every group of macros, what it does and a tested
example.

## Where the macros are

Each group of macros is a file module of the macro library, and `using` that module opens them. Several modules were
renamed when the library became file modules, because a macro module and a runtime module may not share a name:

| `using` | Classic name | Gives you |
|---|---|---|
| *(always open)* | `Nemerle.Core` | `if`, `when`, `unless`, loops, `using`, `lock`, `assert`, `[Record]`, operators such as `<->`, `??`, `**` |
| `Nemerle.Collections` | same | `Hashtable`, `Set`, `Map`, `Heap`, `NList`, and `Map`/`Filter`/`Fold` on every collection |
| `Nemerle.Imperative` | same | `return`, `break`, `continue` |
| `Nemerle.Imperative.GoTo` | same | `goto`, `label` |
| `Nemerle.IOMacros` | `Nemerle.IO` | `printf`, `sprintf`, `fprintf`, `scanf`, `sscanf`, `fscanf`, `print`, `sprint` |
| `Nemerle.UtilityMacros` | `Nemerle.Utility` | `[Accessor]`, `[FlagAccessor]`, `[ExtensionPattern]`, `ExpandEnv` |
| `Nemerle.ExtensionsMacros` | `Nemerle.Extensions` | `[StructuralEquality]`, `[EqualsIgnore]`, `[LexicographicCompareTo]`, `<-` initializers, anonymous classes, tuple helpers |
| `NemerleMacros` | `Nemerle` | `[Memoize]`, `lazy`, `[Lazy]`, `[InheritConstructors]`, `[NotImplemented]`, `[Alias]`, `[OverrideObjectEquals]` |
| `Nemerle.Assertions` | same | `requires`, `ensures`, `[Invariant]`, `expose`, `[NotNull]`, `[NotNullOrEmpty]` |
| `Nemerle.DesignPatterns` | same | `[Singleton]`, `[ProxyPublicMembers]`, `[Aggregate]`, `[AbstractFactory]` |
| `Nemerle.Text` | same | `regexp match` |
| `Nemerle.Late` | same | `late`, `nolate` |
| `Nemerle.English` | same | `and`, `or`, `not` |
| `Nemerle.DiagnosticsMacros` | `Nemerle.Diagnostics` | `time`, `[Trace]` |
| `Nemerle.Logging` | same | `log`, `whenlogging`, `[assembly: LogFunction]`, `[assembly: LogFlag]` |
| `Nemerle.Surround` | same | `surroundwith`, `[assembly: DefineSurround]` |
| `Nemerle.ConcurrencyMacros` | `Nemerle.Concurrency` | chords, and `async expr` on the thread pool |
| `Nemerle.Profiling` | same | `[Profile]`, `profile`, `[assembly: ProfSetup]`, `[ProfDump]` |

Writing `Nemerle.IO.printf` or `using Nemerle.Utility;` from classic code gives an "unbound name" or "custom attribute
could not be found" error: use the new module name.

## Collections

`Nemerle.Collections` has functional collections next to the .NET ones. `Hashtable` is a `Dictionary` whose `Get`
returns an `option` instead of throwing. `Set` and `Map` are immutable trees: adding gives a new collection. `NList`
holds the list functions as plain functions:

```nemerle
using System.Console;
using Nemerle.Collections;

def ages = Hashtable();
ages["ada"] = 36;
ages.Add("alan", 41);
WriteLine(ages.Get("ada"));
WriteLine(ages.Get("grace"));

def primes = Set([7, 2, 5, 3]);
WriteLine(primes.Contains(5));
WriteLine(primes.ToList());

def capitals = Map().Add("France", "Paris").Add("Japan", "Tokyo");
WriteLine(capitals.Find("Japan"));

WriteLine(NList.Range(1, 5));
WriteLine([3, 1, 2].Sort(_ - _));
WriteLine([1, 2, 3].Map(_ * 2).Filter(_ > 2).FoldLeft(0, _ + _))
```

```text
Some (36)
None
True
[2, 3, 5, 7]
Some (Tokyo)
[1, 2, 3, 4]
[1, 2, 3]
10
```

`NList.Range(from, to)` stops before `to`. On arrays and .NET collections these functions are extensions, so they are
called with the extension dot: `array[1, 2].:Map(_ * 2)` (see [Lists, tuples, arrays and strings](03-data.md)).

## Operators

These operators are macros that are always open:

| Operator | Meaning |
|---|---|
| `a <-> b` | swap two mutable places |
| `a ?? b` | `a`, or `b` when `a` is `null` |
| `a?.M` | `a.M`, or the default value of `M`'s type when `a` is `null` (`null` for a reference type, `0` for an `int`) |
| `a ** b` | `a` to the power `b` |
| `xs ::= x` | `xs = x :: xs` |
| `x++`, `x--`, `+=`, `-=`, `*=`, `/=`, `%=`, `&=`, `\|=`, `^=`, `<<=`, `>>=` | as in C# |
| `default(T)` | the default value of `T` |
| `sizeof(T)` | the size of a value type in bytes |
| `nameof(x)` | the written name of `x` |
| `checked(e)`, `unchecked(e)` | arithmetic that throws on overflow / wraps |

```nemerle
using System.Console;

mutable a = 1;
mutable b = 2;
a <-> b;
WriteLine($"$a $b");

def missing : string = null;
WriteLine(missing ?? "default");
WriteLine(missing?.Length);
WriteLine(2 ** 10);

mutable stack = [3];
stack ::= 2;
WriteLine(stack);
WriteLine($"$(default(int)) $(sizeof(long))")
```

```text
2 1
default
0
1024
[2, 3]
0 8
```

`Nemerle.English` adds `and`, `or` and `not` as words for `&&`, `||` and `!`:

```nemerle
using Nemerle.English;

System.Console.WriteLine(true and not false or false)
```

```text
True
```

`<-` from `Nemerle.ExtensionsMacros` sets properties right after an object is made, like C#'s object initializer:

```nemerle
using Nemerle.ExtensionsMacros;

def builder = System.Text.StringBuilder() <- { Capacity = 64 };
System.Console.WriteLine(builder.Capacity)
```

```text
64
```

## Statements

`while`, `for` and `foreach` take an `otherwise` part that runs when the body never ran. `do … while` runs the body
first. `ignore(e)` evaluates and discards, like `_ = e`:

```nemerle
using System.Console;

mutable n = 0;
do { n++ } while (n < 3);
WriteLine(n);

def none : list[int] = [];
foreach (x in none) Write(x) otherwise WriteLine("nothing in the list");
while (n > 10) { n-- } otherwise WriteLine("the loop never ran");
for (mutable i = 0; i < 0; i++) Write(i) otherwise WriteLine("nor did this one");
ignore(n + 1)
```

```text
3
nothing in the list
the loop never ran
nor did this one
```

`using` takes several resources, disposed in reverse order. A `catch` after it handles exceptions of the body (not of
opening the resources). `lock (o) body` holds a monitor on `o` around the body:

```nemerle
using System.Console;
using System.IO;

Read() : void
{
  using (first = StringReader("a"), second = StringReader("b"))
    WriteLine(first.ReadToEnd() + second.ReadToEnd());

  using (reader = StringReader("x"))
    throw InvalidDataException("bad data")
  catch
  {
    | e is InvalidDataException => WriteLine("caught: " + e.Message)
  }

  def gate = object();
  lock (gate) WriteLine("inside the lock")
}

Read()
```

```text
ab
caught: bad data
inside the lock
```

`return`, `break` and `continue` come from `Nemerle.Imperative`, and `goto`/`label` from `Nemerle.Imperative.GoTo`:

```nemerle
using System.Console;
using Nemerle.Imperative;
using Nemerle.Imperative.GoTo;

FirstBig(xs : list[int]) : int
{
  foreach (x in xs)
    when (x > 5) return x;
  0
}

Count() : void
{
  mutable i = 0;
  label again;
  i++;
  when (i < 3) goto again;
  WriteLine($"counted to $i")
}

WriteLine(FirstBig([5, 6, 7]));
Count()
```

```text
6
counted to 3
```

`assert(cond, message)` and `abort(message)` throw `AssertionException`; `DebugPrint(e)` prints an expression and its
value:

```nemerle
using System.Console;

DebugPrint(1 + 2);
try { abort("stop here") } catch { | e => WriteLine(e.GetType().Name) }
try { assert(1 > 2, "math broke") } catch { | e => WriteLine(e.Message.EndsWith("math broke")) }
```

```text
1 + 2 ==> 3
AssertionException
True
```

## Records

`[Record]` writes the constructor that takes every field in order. `Exclude` and `Include` choose the fields,
`[RecordIgnore]` leaves one out at its declaration, and `NotNull` checks the given arguments:

```nemerle
using System.Console;

[Record(Exclude = [cache])]
class User
{
  public Name : string;
  public Age : int;
  public mutable cache : string;
}

[Record]
class Person
{
  public Name : string;
  [RecordIgnore] public Note : string = "none";
}

[Record(NotNull = [Name])]
class Tag { public Name : string; }

WriteLine(User("ada", 36).Age);
WriteLine(Person("alan").Note);
try { _ = Tag(null) } catch { | e => WriteLine(e.GetType().Name) }
```

```text
36
none
ArgumentNullException
```

## Properties from fields: `[Accessor]`, `[FlagAccessor]`

`[Accessor]` on a field makes a public property for it, named in PascalCase. `flags = WantSetter` adds a setter (the
field must be `mutable`). `[FlagAccessor]` makes one `bool` property per flag of an enum field:

```nemerle
using System.Console;
using Nemerle.UtilityMacros;

class Point
{
  [Accessor] x : int;
  [Accessor(flags = WantSetter)] mutable y : int;

  public this(x : int, y : int) { this.x = x; this.y = y }
}

class Window
{
  [FlagAccessor(Visible, Enabled, flags = WantSetter)] mutable state : State;
  public enum State { | Visible = 1 | Enabled = 2 }
}

def p = Point(1, 2);
p.Y = 5;
WriteLine($"$(p.X), $(p.Y)");

def w = Window();
w.Visible = true;
WriteLine($"$(w.Visible) $(w.Enabled)")
```

```text
1, 5
True False
```

## Equality and ordering

A class compares by reference unless it says otherwise; so does a variant. `[StructuralEquality]` generates `Equals`,
`GetHashCode` and `==` that compare the fields; `Ignore = [...]` or `[EqualsIgnore]` leaves some out.
`[StructuralHashCode]` alone generates only the `GetHashCode`. `[LexicographicCompareTo]` generates `CompareTo`,
comparing field by field. `[OverrideObjectEquals]` on a typed
`Equals(other : T)` adds the `Equals(object)` override that calls it:

```nemerle
using System.Console;
using Nemerle.ExtensionsMacros;
using NemerleMacros;

[Record, StructuralEquality]
class Money { public Amount : decimal; public Currency : string; }

[Record, StructuralEquality]
class Item { public Id : int; [EqualsIgnore] public Note : string; }

[StructuralEquality]
variant Shape { | Circle { r : int } | Dot }

[Record, LexicographicCompareTo]
class Version { public Major : int; public Minor : int; }

[Record, StructuralHashCode]
class Key { public Name : string; public Slot : int; }

class Box
{
  public Value : int;
  public this(v : int) { Value = v }
  [OverrideObjectEquals]
  public Equals(other : Box) : bool { Value == other.Value }
}

WriteLine(Money(5, "EUR") == Money(5, "EUR"));
WriteLine(Money(5, "EUR") == Money(5, "USD"));
WriteLine(Item(1, "first") == Item(1, "second"));
WriteLine(Shape.Circle(1) == Shape.Circle(1));
WriteLine(Version(1, 2).CompareTo(Version(1, 10)));
WriteLine(Key("a", 1).GetHashCode() == Key("a", 1).GetHashCode());
WriteLine(Box(1).Equals(Box(1) : object))
```

```text
True
False
True
True
-1
True
True
```

### Anonymous classes

`new (name = value, ...)` makes an object of a class the compiler writes for that list of field names, with
read-only properties, structural `==`, `GetHashCode` and a `ToString`. `new [a, b] (x, y)` names the fields of values
given in order:

```nemerle
using System.Console;
using Nemerle.ExtensionsMacros;

def ada = new (name = "ada", age = 36);
WriteLine($"$(ada.name) is $(ada.age)");
WriteLine(ada == new (name = "ada", age = 36));
WriteLine(ada);
def pair = new [first, second] (1, "two");
WriteLine(pair.second)
```

```text
ada is 36
True
{ name = ada, age = 36 }
two
```

## Methods: `[Memoize]`, `[Lazy]`, `[Alias]`, `[NotImplemented]`

`[Memoize]` keeps the result of each call and returns it the next time the same arguments come in. `lazy(e)` makes a
`LazyValue` computed on first use, and `[Lazy]` on a parameter takes one. `[Alias(Name)]` gives a method a second name
(a parameterless one becomes a property). `[NotImplemented]` gives an empty body that throws
`NotImplementedException`:

```nemerle
using System.Console;
using NemerleMacros;

module Fib
{
  [Memoize]
  public Of(n : int) : long
  {
    if (n < 2) n else Of(n - 1) + Of(n - 2)
  }
}

Twice([Lazy] x : int) : int { x + x }

class Shape
{
  [Alias(Size)] public Count() : int { 3 }
  [NotImplemented] public Area() : double { }
}

WriteLine(Fib.Of(80));
WriteLine(Twice(lazy({ WriteLine("computed once"); 21 })));
WriteLine(Shape().Size);
try { _ = Shape().Area() } catch { | e => WriteLine(e.GetType().Name) }
```

```text
23416728348467685
computed once
42
3
NotImplementedException
```

Without `[Memoize]` the naive Fibonacci above would take years.

## Contracts: `requires`, `ensures`, `[Invariant]`, `[NotNull]`

Design by contract is part of classic Nemerle. `requires` checks the arguments before the body runs, `ensures` checks
the result (called `value`) after it, and `otherwise` gives what to do instead of throwing. `[NotNull]` on a parameter
throws `ArgumentNullException` for `null`, `[NotNullOrEmpty]` `ArgumentException` for an empty string too. A failed
contract throws `AssertionException`:

```nemerle
using System.Console;
using Nemerle.Assertions;

Divide(a : int, b : int) : int
  requires b != 0
  ensures value * b <= a
{
  a / b
}

Greet([NotNull] name : string) : string { "hello, " + name }
Shout([NotNullOrEmpty] text : string) : string { text.ToUpper() }

WriteLine(Divide(7, 2));
try { _ = Divide(1, 0) } catch { | e => WriteLine(e.GetType().Name) }
try { _ = Greet(null) } catch { | e => WriteLine(e.GetType().Name) }
try { _ = Shout("") } catch { | e => WriteLine(e.GetType().Name) }
```

```text
3
AssertionException
ArgumentNullException
ArgumentException
```

`[Invariant(condition)]` on a class states something that must hold between changes. Code that changes the state runs
inside `expose (this) { ... }`, and the invariant is checked when that block ends:

```nemerle
using System.Console;
using Nemerle.Assertions;

[Invariant(balance >= 0)]
class Wallet
{
  mutable balance : int;

  public Spend(amount : int) : void
  {
    expose (this) { balance -= amount }
  }
}

try { Wallet().Spend(5) } catch { | e => WriteLine(e.GetType().Name) }
```

```text
AssertionException
```

## Design patterns

- `[Singleton]` adds a static `Instance` property and makes the constructor private.
- `[ProxyPublicMembers]` on a field gives the class every public method of that field's type, forwarding to the field.
- `[Aggregate(A, B)]` adds a proxied field of each type and an `_initA(...)` method per constructor to set it.
- `[AbstractFactory(A, B)]` adds a virtual `CreateA(...)` per constructor of each type.
- `[InheritConstructors]` repeats the base class's constructors, which is mostly useful for exceptions.

```nemerle
using System.Console;
using NemerleMacros;
using Nemerle.DesignPatterns;

[Singleton]
class Settings
{
  public Theme : string;
  this() { Theme = "dark" }
}

class Logger { public Log(text : string) : void { WriteLine("log: " + text) } }
class Service { [ProxyPublicMembers] logger : Logger = Logger(); }

class Engine { public Start() : string { "started" } }
class Wheels { public Count() : int { 4 } }
[Aggregate(Engine, Wheels)]
class Car { public this() { _initEngine(); _initWheels() } }

class Widget { public Kind : string { get { "widget" } } }
[AbstractFactory(Widget)]
class Factory { }

class AppError : System.Exception { public this(message : string) { base(message) } }
[InheritConstructors]
class NotFound : AppError { }

WriteLine(Settings.Instance.Theme);
Service().Log("ready");
def car = Car();
WriteLine($"$(car.Start()) on $(car.Count()) wheels");
WriteLine(Factory().CreateWidget().Kind);
WriteLine(NotFound("no such user").Message)
```

```text
dark
log: ready
started on 4 wheels
widget
no such user
```

A `[Singleton]` class sets its fields in its constructor: a field initializer (`public Theme : string = "dark";`)
makes a second constructor, which is an error.

## Text

`regexp match` matches a string against regular expressions. Named groups become variables, and `name : int`
converts the group:

```nemerle
using System.Console;
using Nemerle.Text;

Describe(date : string) : string
{
  regexp match (date)
  {
    | @"(?<year : int>\d+)-(?<month>\d+)-\d+" => $"year $(year + 1), month $month"
    | _ => "not a date"
  }
}

WriteLine(Describe("2026-12-14"));
WriteLine(Describe("tomorrow"))
```

```text
year 2027, month 12
not a date
```

`Nemerle.IOMacros` prints and reads. `print`/`sprint` take an interpolated string like `$"..."`; `printf`,
`sprintf` and `fprintf` (to a `TextWriter`) take C-style formats, checked against the arguments when compiling;
`scanf`, `sscanf` (from a string) and `fscanf` read values back:

```nemerle
using Nemerle.IOMacros;

def count = 3;
print("$count items\n");
def text = sprintf("%d%%", 42);
printf("%s done\n", text);
fprintf(System.Console.Out, "%s!\n", "to a writer");
def (a, b) = sscanf("12 34", "%d %d");
printf("%d\n", a + b)
```

```text
3 items
42% done
to a writer!
46
```

`ExpandEnv("text $NAME")` from `Nemerle.UtilityMacros` replaces `$NAME` with the environment variable.

## Calls resolved at run time: `late`

`late` resolves member access by reflection when the program runs, like `dynamic` in C#. It works on any `object`;
`nolate` turns it off again for a part of the expression:

```nemerle
using System.Console;
using Nemerle.Late;

def something : object = "hello";
WriteLine(late something.Length);
WriteLine(late something.ToUpper())
```

```text
5
HELLO
```

[`dynamic` values](12-dotnet.md#dynamic-values) are the checked way to use C# `dynamic` APIs.

## Tuples and patterns

`TupleMap(f, t)` applies `f` to each element of a tuple, `SelectFromTuple(k, n, t)` takes element `k` (from 1) of an
`n`-tuple, and `PrintTuple(t, n)` prints its elements, one per line. `[assembly: ExtensionPattern(T, Name(args) = ...)]`
declares a pattern that matches a class by its properties:

```nemerle
using System.Console;
using Nemerle.ExtensionsMacros;
using Nemerle.UtilityMacros;

class Square
{
  public Side : int;
  public this(side : int) { Side = side }
}
[assembly: ExtensionPattern(Square, Sq(side) = Square where (Side = side))]

WriteLine(TupleMap(x => x.ToString().Length, (10, 200)));
WriteLine(SelectFromTuple(2, 3, (1, "two", 3.0)));
match (Square(4)) { | Sq(n) => WriteLine($"a square of side $n") }
```

```text
(2, 3)
two
a square of side 4
```

## Diagnostics

`time e` runs `e`, prints how long it took after the source location, and gives `e`'s value:

```nemerle
using Nemerle.DiagnosticsMacros;

def answer = time { 6 * 7 };   // prints main.n:3:...: execution took 00:00:00.0000020
System.Console.WriteLine(answer)
```

`[Trace]` on a method prints each expression as it runs. `Nemerle.Logging` is a switchable log: the assembly names a
log function and flags, `log(FLAG, ...)` writes when the flag is on, `whenlogging(FLAG) body` runs code only then, and
a flag that is off compiles to nothing. `surroundwith (name) e` wraps `e` in a before/after pair declared once:

```nemerle
using System.Console;
using Nemerle.Logging;
using Nemerle.Surround;

[assembly: LogFunction(WriteLine)]
[assembly: LogFlag(VERBOSE, true)]
[assembly: DefineSurround("brackets", false, Write("["), Write("]"))]

log(VERBOSE, "verbose logging is on");
whenlogging(VERBOSE) WriteLine("extra checks run");
surroundwith (brackets) Write("inside");
WriteLine()
```

```text
verbose logging is on
extra checks run
[inside]
```

`Nemerle.Profiling` (`[assembly: ProfSetup]`, `[Profile]` on methods, `profile (name) body`, `[ProfDump]` on the
method that prints the report) counts calls and time per method.

## Chords

`Nemerle.ConcurrencyMacros` has join-calculus chords from classic Nemerle. A `[ChordMember]` method only queues its
call; a method with a `chord` body waits until the calls it needs are queued. `async e` runs `e` on the thread pool:

```nemerle
using System.Console;
using Nemerle.ConcurrencyMacros;

class Mailbox
{
  [ChordMember] public Put(text : string) : void;

  public Take() : string
  chord {
    | Put => text
  }
}

async Later() : System.Threading.Tasks.Task[string]
{
  await System.Threading.Tasks.Task.Yield();
  "and from an async function"
}

def box = Mailbox();
async box.Put("hello from the pool");
WriteLine(box.Take());
WriteLine(Later().Result)
```

```text
hello from the pool
and from an async function
```

That `async` is the classic expression form. Before a declaration or a lambda, `async` keeps its meaning of an
[async function](12-dotnet.md#async-functions), also in a file that opens `Nemerle.ConcurrencyMacros`; classic's
`async` method modifier is written `[Async]` there.

## Other macros

These need files or services outside an example, so they are listed only:

| Macro | Module | What it does |
|---|---|---|
| `[assembly: Resource("file.resx")]` | `Nemerle.Macro` | a typed class for the strings of a resource file |
| `[assembly: Settings("file.settings")]` | `Nemerle.Macro` | a typed class for an application settings file |
| `ExecuteReader`, `ExecuteNonQuery`, `ExecuteScalar`, `ExecuteReaderLoop`, `[ConfigureConnection]` | `Nemerle.Data` | SQL whose parameters are `$name` locals, checked against the database when compiling |
| `[XmlSerializable]` | `Nemerle.Xml.Serialization` | XML serialization code for a class |
| `[StringTemplateGroup]`, `s"..."` | `StringTemplate` | text templates as methods |
| `[assembly: GeneratedAssemblyVersion("...")]` | `Nemerle.UtilityMacros` | an assembly version from environment values and the git revision |
| `Macros.Symbol`, `ImplicitCTX()`, `[Hygienic]`, `pretty_print_expr` | `Nemerle.Macros` | helpers for writing macros |
