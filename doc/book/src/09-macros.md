# Macros

A macro is a function that runs inside the compiler. It receives code and returns code. Much of what looks like built-in
syntax is macros: `when`, `unless`, `foreach`, `repeat`, string interpolation and `[Record]`. You can write your own,
and they look exactly like the built-in ones.

## Using macros

Macros come from libraries and are opened with `using`, like functions. A few useful standard ones:

```nemerle
using System.Console;
using Nemerle.IOMacros;     // printf, sprintf
using NemerleMacros;        // lazy
using Nemerle.Imperative;   // break, continue, return

printf("%d + %d = %d\n", 2, 3, 2 + 3);

def value = lazy({ WriteLine("computing"); 42 });
WriteLine("before");
WriteLine(value.Value);

foreach (n in [1, 2, 3, 4, 5])
{
  when (n == 4) break;
  Write(n)
}
WriteLine()
```

```text
2 + 3 = 5
before
computing
42
123
```

## Writing a macro

A macro is declared with `macro` in a library that references `Nemerle.Compiler.dll`. Its body builds code with a
*quotation*, `<[ ... ]>`, and `$name` splices code in:

```nemerle,lib=mymacros
// ncc: -r:{toolchain}/Nemerle.Compiler.dll
// file: mymacros.n
using Nemerle.Compiler;

macro twice(e)
{
  <[ $e * 2 ]>
}

macro swap(a, b)
{
  <[ def tmp = $a; $a = $b; $b = tmp ]>
}
```

A program that references the library uses the macros like functions:

```nemerle
// ncc: -r:{chapter}/mymacros.dll
using System.Console;
using mymacros;

WriteLine(twice(21));
mutable a = 1;
mutable b = 2;
swap(a, b);
WriteLine($"$a $b")
```

```text
42
2 1
```

Unlike a function, `twice` receives the *code* `21`, not its value, and `swap` changes the caller's variables. That is
something no function can do.

A macro can't be used in the compilation that defines it, because the compiler needs the macro compiled before it can
run it. That is why macros live in their own library.

## New syntax

`syntax (...)` gives a macro its own syntax instead of a call:

```nemerle,lib=loops
// ncc: -r:{toolchain}/Nemerle.Compiler.dll
// file: loops.n
using Nemerle.Compiler;

macro forever(body)
syntax ("forever", body)
{
  <[ while (true) $body ]>
}
```

```nemerle
// ncc: -r:{chapter}/loops.dll
using System.Console;
using Nemerle.Imperative;
using loops;

mutable n = 0;
forever
{
  n++;
  when (n == 3) break
}
WriteLine(n)
```

```text
3
```

## Looking at code

A quotation is also a pattern, so a macro can take apart the code it receives:

```nemerle,lib=inspect
// ncc: -r:{toolchain}/Nemerle.Compiler.dll
// file: inspect.n
using Nemerle.Compiler;

macro describe(e)
{
  match (e)
  {
    | <[ $left + $right ]> => <[ "a sum of " + $(left.ToString() : string) + " and " + $(right.ToString() : string) ]>
    | <[ $f($arg) ]> => <[ "a call of " + $(f.ToString() : string) ]>
    | _ => <[ "something else" ]>
  }
}
```

```nemerle
// ncc: -r:{chapter}/inspect.dll
using System.Console;
using inspect;

WriteLine(describe(1 + 2));
WriteLine(describe(Foo(3)));
WriteLine(describe(7))
```

```text
a sum of 1 and 2
a call of Foo
something else
```

`$(value : string)` splices a value as a literal of that type. Code is held in `PExpr` objects, so a macro can print
them, compare them and build new ones.

## Macros on declarations

A macro can also be an attribute. It then receives the declaration and may add to it. Here it adds a method to every
class it marks:

```nemerle,lib=greeter
// ncc: -r:{toolchain}/Nemerle.Compiler.dll
// file: greeter.n
using Nemerle.Compiler;

[MacroUsage(MacroPhase.BeforeInheritance, MacroTargets.Class)]
macro Greeter(type : TypeBuilder)
{
  type.Define(<[ decl: public Hello() : string { "hello from " + $(type.Name : string) } ]>)
}
```

```nemerle
// ncc: -r:{chapter}/greeter.dll
using System.Console;
using greeter;

[Greeter]
public class Robot {}

WriteLine(Robot().Hello())
```

```text
hello from Robot
```

`MacroPhase` chooses when the macro runs. `BeforeInheritance` runs before types are related to each other;
`WithTypedMembers` runs when member types are known, so a macro can inspect them. `[Record]` is an attribute macro of
this kind.

## Macro zones

`<{ ... }>` delimits a macro zone. Its meaning depends on its position: inside an expression or a function it is a
block with local bindings; at a file or type declaration position it contributes declarations at that position.

```nemerle
<{ Answer():int { 42 } }>
def value = <{ def x = Answer(); x + 1 }>;
System.Console.WriteLine(value)
```

```text
43
```

Macros inside the zone use ordinary visibility and `using`. A zone does not make an unimported macro visible.
Existing quotation and splice syntax, `<[ ... ]>` and `$e`, keeps its separate meaning. Expanded code is checked
as ordinary Nemerle code in the position where the zone appears.

### Owning a zone's syntax

A provider marked `[Nemerle.Internal.MacroZone]` receives the zone before its contents are parsed as ordinary
Nemerle. Its two parameters are a `MacroZoneContext` and the raw `Token` brace group, with the provider's name
removed. The provider can construct an expression AST, insert member ASTs, or return replacement token groups.
It lives in a compiled macro library and is opened with the library's ordinary `using`.

```nemerle,lib=zone_dsl
// ncc: -r:{toolchain}/Nemerle.Compiler.dll
// file: zone_dsl.n
using Nemerle.Compiler;
using Nemerle.Compiler.macro_zones;

[Nemerle.Internal.MacroZone]
macro answer(context, body)
{
  _ = body;
  if (context.Position == MacroZonePosition.Expression)
    MacroZoneExpansion.Expression(<[ 42 ]>)
  else
    MacroZoneExpansion.Members([
      <[ decl: public $(context.UseSite("Answer") : name)():int { 42 } ]>
    ])
}
```

```nemerle
// ncc: -r:{chapter}/zone_dsl.dll
using zone_dsl;

<{ answer declarations go here !! }>
def value = <{ answer different syntax here !! }>;
System.Console.WriteLine(Answer() + value)
```

```text
84
```

`context.Position` distinguishes file, member, and expression insertion. An expression position requires an
expression result; a member position requires members. File positions accept members or top-level expressions.
`MacroZoneExpansion.Tokens(context.ParseTokens(text))` sends replacement tokens through normal parsing.
`context.ParseExpression(body)` parses a raw fragment using the caller's bindings, including local variables.
Quotations retain definition-site hygiene; `context.UseSite(name)` deliberately introduces a name visible to the
caller. Return fresh AST nodes for each expansion, as with ordinary macros.

Providers add no keywords to surrounding Nemerle code. A normal function, lambda, or macro may have the same name.
Two visible providers with the same name are ambiguous; qualify the selection, for example
`<{ zone_dsl.answer ... }>`. The normal lexer still groups strings, comments, and balanced delimiters inside the
zone. Provider failures are reported at the zone, and the language server recognizes the provider name as a macro
with hover and definition navigation. Parser-stage providers run before typing; emit ordinary macro calls when
part of the expansion needs the existing typed-macro phases.

## Macros and the license

Macros change the language. This fork's license therefore asks that a distributed macro library, and any macro or
grammar definition built into a distributed program, come with its source under the GPL (see `NOTICE.md`). A program
that only *uses* macros can stay closed.
