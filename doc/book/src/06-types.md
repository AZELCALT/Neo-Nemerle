# Classes, structs and interfaces

## Classes

A class has fields, a constructor called `this`, properties and methods. Members are private unless marked otherwise:

```nemerle
using System.Console;

public class Account
{
  mutable balance : decimal;
  public Owner : string { get; }

  public this(owner : string, opening : decimal)
  {
    Owner = owner;
    balance = opening;
  }

  public Balance : decimal { get { balance } }

  public Deposit(amount : decimal) : void
  {
    when (amount <= 0) throw System.ArgumentException("amount must be positive");
    balance += amount
  }
}

def account = Account("ada", 100);
account.Deposit(50);
WriteLine($"$(account.Owner): $(account.Balance)")
```

```text
ada: 150
```

- **Fields** are immutable unless declared `mutable`.
- **`{ get; }`** declares an auto-property that only the constructor can set; **`{ get; set; }`** one that anyone can.
- **`new` isn't used** to create objects: `Account("ada", 100)` calls the constructor.

## Ownership-policy fields

`let Name[Policy]:Type` attaches an ownership rule to a field's storage slot.
Its CLR type stays `Type`. An owned holder can transfer an owned field or borrow
it for a smaller scope:

```nemerle
rule Owner { owned; }
rule Reader { shared; }
rule Frozen { immutable; }

class Bundle
{
  public let Values[Owner]:array[int] = array[42];
  public let Version[Frozen]:int;
  public this() { Version=1; }
}

Run():void
{
  let bundle[Owner]:Bundle = Bundle();
  {
    let view[Reader]:array[int] = bundle.Values;
    System.Console.WriteLine(view[0]);
  }
  bundle.Values=array[43];
  System.Console.WriteLine(bundle.Values[0]+bundle.Version);
}
Run();
```

```text
42
44
```

While `view` is live, writing through it, replacing `Values`, moving its owner,
or replacing `bundle` is rejected. Its loan ends at the inner scope's exit, so
the later replacement is valid. An immutable field such as `Version` can be
initialized by its declaring constructor and is read-only afterwards; copying
its immutable scalar value into a separate local is allowed.
Loans track their storage paths: borrowing one field does not prevent moving or
replacing a disjoint sibling, while overlapping paths and whole-owner replacement
remain protected.

An exclusive loan can update an owned field and replace its value. Rebinding
the loan writes back to the field, rather than changing only a temporary local:

```nemerle
rule Owner { owned; }
rule Writer { exclusive; }

class Bundle
{
  public let Values[Owner]:array[int] = array[42];
}

Run():void
{
  let bundle[Owner]:Bundle = Bundle();
  {
    let edit[Writer]:array[int] = bundle.Values;
    edit=array[44];
  }
  System.Console.WriteLine(bundle.Values[0]);
}
Run();
```

```text
44
```

Overlapping access through the owner is rejected while `edit` is live.
Exclusive access also needs evidence that the storage has no outside aliases.
An `owned` declaration alone cannot establish this: a constructor might publish
`this`. The compiler checks source constructor bodies and their owned-child
construction dependencies, and carries successful proofs in compiled libraries.
Currently this proof supports scalar constructor parameters and checked fresh
owned children; it does not infer arbitrary reference-parameter or foreign CLR
constructor alias contracts. After a branch merge, every possible constructor
must satisfy the proof. Replacing a resource-bearing owned field cleans up its
previous value; the holder later cleans up the replacement.
An exclusive receiver does not make an ordinary reference field's referent
exclusive. Such shared data retains its normal synchronization guards.

Owned fields participate in the owned holder's cleanup. Transferring one field
leaves its siblings with the holder; transferring the whole holder after a
partial move is rejected until the missing field is restored. These rules call
resource cleanup hooks and preserve CLR garbage collection.

The checked field contracts travel through compiled Nemerle libraries. C# uses
ordinary library wrappers around ownership-aware operations. Shared/exclusive
field origins and borrows stored in escaping objects still need lifetime
contracts; the working scoped borrow above is from an explicitly owned path.
See [ownership-qualified locals](02-common-concepts.md#ownership-qualified-locals)
and [the current implementation status](14-language-facilities.md).

## `[Record]`

Writing a constructor that just copies its parameters into fields is common enough to have a macro. `[Record]` writes
it for you, taking the fields in order:

```nemerle
using System.Console;

[Record]
public class Point
{
  public X : int;
  public Y : int;
  public override ToString() : string { $"($X, $Y)" }
}

WriteLine(Point(3, 4))
```

```text
(3, 4)
```

## Inheritance

Classes inherit from one base class and any number of interfaces. Methods that may be overridden are `virtual` or
`abstract`, and the override says `override`:

```nemerle
using System.Console;

public abstract class Animal
{
  public abstract Sound() : string;
  public virtual Describe() : string { "an animal that says " + Sound() }
}

public class Dog : Animal
{
  public override Sound() : string { "woof" }
}

public class Puppy : Dog
{
  public override Describe() : string { "a small dog, " + base.Describe() }
}

foreach (a in [Dog() : Animal, Puppy()])
  WriteLine(a.Describe())
```

```text
an animal that says woof
a small dog, an animal that says woof
```

`base.Describe()` calls the version of the class it inherits from (`Dog`'s, which is `Animal`'s). `Dog() : Animal`
states the element type, so the list is a `list[Animal]` rather than a `list[Dog]`.

## Interfaces

```nemerle
using System.Console;

public interface IShape
{
  Area() : double;
  Name : string { get; }
}

public class Square : IShape
{
  side : double;
  public this(side : double) { this.side = side }
  public Area() : double { side * side }
  public Name : string { get { "square" } }
}

def shape : IShape = Square(3.0);
WriteLine($"$(shape.Name) of area $(shape.Area())")
```

```text
square of area 9
```

An interface can build on others, and a member can implement an interface's member under another name with
`implements`: it is then the interface's only, not one of the class's own:

```nemerle
using System.Console;

public interface IShape { Area() : double; }
public interface INamed { Name : string { get; } }
public interface IFigure : IShape, INamed { }

public class Circle : IFigure
{
  radius : double;
  public this(radius : double) { this.radius = radius }
  public Area() : double { 3.0 * radius * radius }
  // (for the interface only: a Circle has no Name of its own)
  private label : string implements INamed.Name { get { "circle" } }
}

def figure : IFigure = Circle(2.0);
WriteLine($"$(figure.Name): $(figure.Area())")
```

```text
circle: 12
```

## Structs

A `struct` is a value type. It is copied on assignment and stored inline, like .NET's `int` or `DateTime`:

```nemerle
using System.Console;

[Record]
public struct Size
{
  public Width : int;
  public Height : int;
}

def a = Size(2, 3);
mutable b = a;
b = Size(10, b.Height);
WriteLine($"$(a.Width) $(b.Width)")
```

```text
2 10
```

A struct can have constructors, methods and properties, and implement interfaces. It cannot derive from another type,
and its parameterless constructor is always there: it gives every field its default (zero, `false`, `null`). A struct
stored as an interface is boxed: a copy of it lives in the heap:

```nemerle
using System.Console;

public interface IArea { Area() : int; }

public struct Rect : IArea
{
  public Width : int;
  public Height : int;
  public this(w : int, h : int) { Width = w; Height = h }
  public Area() : int { Width * Height }
  public Scaled(by : int) : Rect { Rect(Width * by, Height * by) }
}

def r = Rect(2, 3);
def bigger = r.Scaled(2);
def empty = Rect();
def shape : IArea = bigger;
WriteLine($"$(r.Area()) $(bigger.Area()) $(empty.Width) $(shape.Area())")
```

```text
6 24 0 24
```

Since a struct is copied, an `extend` compiled after it (chapter 7) cannot add to it: the extension slot is only on
classes. One in the same program can, as for any exported type.

## Static members and `module`

`static` members belong to the type rather than to an instance. A `module` is a class whose members are all static,
and which can't be instantiated:

```nemerle
using System.Console;

public class Temperature
{
  public static Freezing : double = 0.0;
  public static ToFahrenheit(celsius : double) : double { celsius * 9.0 / 5.0 + 32.0 }
}

public module Convert
{
  public Kilometres(miles : double) : double { miles * 1.609344 }
}

WriteLine(Temperature.ToFahrenheit(100.0));
WriteLine(Convert.Kilometres(10.0))
```

```text
212
16.09344
```

Every file is itself a module, as Chapter 7 explains. Its top-level functions are its static members.

## Generic types

```nemerle
using System.Console;

public class Stack[T]
{
  mutable items : list[T] = [];
  public Push(item : T) : void { items = item :: items }
  public Pop() : T
  {
    match (items)
    {
      | top :: rest => items = rest; top
      | [] => throw System.InvalidOperationException("empty stack")
    }
  }
  public IsEmpty : bool { get { items.IsEmpty } }
}

def stack = Stack();
stack.Push("a");
stack.Push("b");
WriteLine(stack.Pop());
WriteLine(stack.IsEmpty)
```

```text
b
False
```

`Stack()` needs no type argument here; the compiler infers `Stack[string]` from the pushes.

A generic type can be owned like any other: the ownership policy is on the variable, not on the type. `Slot[T]` below
knows nothing about ownership, and is disposed of by the function that takes it over:

```nemerle
using Nemerle.Imperative;
rule Owner { owned; }

class Slot[T] : System.IDisposable
{
  public Value : T;
  public this(value : T) { Value = value }
  public Dispose() : void { System.Console.WriteLine("closed") }
}

pseudo T;
Finish(slot[Owner] : Slot[T]) : void { System.Console.WriteLine(slot.Value.ToString()) }

Run() : void
{
  let slot[Owner] : Slot[int] = Slot(42);
  Finish(slot)
}
Run();
```

```text
42
closed
```

## Higher-kinded types

A type parameter can stand for a generic type itself, such as `List` or an array, instead of a finished type such as
`List[int]`. Declare the names with [`pseudo`](02-common-concepts.md#declaring-generic-names) and apply one to the
other. `F[T]` below is "some container `F` of `T`":

```nemerle
using System.Collections.Generic;

pseudo F, T;
First(values : F[T]) : T { values[0] }

pseudo F, T;
Append(values : F[T], value : T) : void { values.Add(value) }

pseudo F, T;
Same(values : F[T]) : F[T] { values }

def numbers = List([42, 43]);
Append(numbers, 44);
System.Console.WriteLine(First(numbers));
System.Console.WriteLine(First(array["a", "b"]));
def kept : List[int] = Same(numbers);
System.Console.WriteLine(kept.Count);
```

```text
42
a
3
```

`F` needs no declared interface. The compiler reads what the function does with `values` (an index, a property, a
method) and checks that each type it is called with has that member. A function that passes its `F[T]` on asks for what
the other function needs:

```nemerle
using System.Collections.Generic;

pseudo F, T;
Count(values : F[T]) : int { values.Count }

pseudo G, U;
IsEmpty(values : G[U]) : bool { Count(values) == 0 }

System.Console.WriteLine(IsEmpty(List.[int]()));
```

```text
True
```

A type with several parameters is applied from the left: in `Dictionary[string, int]`, `F` is `Dictionary[string, _]`
and `T` is `int`. The result of such an access takes its type from where it is used, so it goes where a type is
expected, as the function's result does above.

.NET has no higher-kinded generics. The compiler writes a typed adapter for each use, so a call costs a little more
than an ordinary generic one, and a library gives C# callers a wrapper with ordinary types. These are the
building blocks for functors and similar abstractions. A type that stores its value under another name or shape needs
a function of its own.

## Indexers and operators

```nemerle
using System.Console;

[Record]
public class Vector
{
  public X : int;
  public Y : int;
  public static @+(a : Vector, b : Vector) : Vector { Vector(a.X + b.X, a.Y + b.Y) }
  public Item[index : int] : int { get { if (index == 0) X else Y } }
}

def v = Vector(1, 2) + Vector(10, 20);
WriteLine($"$(v[0]) $(v[1])")
```

```text
11 22
```

An operator is a static method named `@` followed by the operator. A property named `Item` with parameters is the
type's indexer.
