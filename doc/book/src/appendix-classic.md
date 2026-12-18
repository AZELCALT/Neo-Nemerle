# Appendix: coming from classic Nemerle

Classic Nemerle code mostly compiles unchanged. This appendix lists every place where the revived language differs,
with what to write instead. Each difference is tested like the rest of the book.

## Files instead of namespaces

A source file is its module, named by its path: `util/text.n` is `util.text`. `namespace` blocks are an error:

```nemerle,fail
namespace Shapes { public class Circle { } }
```

```text
namespace declarations are not allowed
```

- Put the code in a file whose path gives the name, or start the file with `register Shapes;`
  ([Logical folders](07-files-and-modules.md#logical-folders-register)).
- Group members inside one file with `mask` ([Grouping inside a file](07-files-and-modules.md#grouping-inside-a-file-mask)).
- `partial` is gone: a type is declared in one file, and other files add members with `extend T { ... }`
  ([Adding to a type](07-files-and-modules.md#adding-to-a-type-extend)).
- Functions and values written at the top of a file are members of the file's module and are **public** by default:
  another file reaches them after `using` the module. Inside a class the classic rule holds: members are private
  unless marked. `hidden` (seen by the folder's modules) and file-only `private` are new
  ([Visibility](07-files-and-modules.md#visibility)).
- Any file can have top-level code. The program's starting file is `main.n` (or the one `-main:` names).
- Classic's root types (`list`, `option`, `Nemerle.Core.*`) are in the module `Nemerle.Core`. Nemerle code still
  writes `list[int]`; C# and reflection see `Nemerle.Core+list`1`.

## The standard macros moved

The standard macros are file modules of `Nemerle.Macros.dll`, and several have new names: `Nemerle.IO` is now
`Nemerle.IOMacros`, `Nemerle.Utility` is `Nemerle.UtilityMacros`, `Nemerle.Extensions` is `Nemerle.ExtensionsMacros`,
the root `Nemerle` macros (`lazy`, `[Memoize]`) are `NemerleMacros`, `Nemerle.Diagnostics` is
`Nemerle.DiagnosticsMacros` and `Nemerle.Concurrency` is `Nemerle.ConcurrencyMacros`. The classic names still reach
them, opened or qualified:

```nemerle
using Nemerle.IO;

printf("%d\n", 1);
Nemerle.IO.printf("%d\n", 2);
```

```text
1
2
```

The [standard library chapter](16-standard-library.md#where-the-macros-are) has the full table. Computation
expressions (`comp enumerable`, `comp async`) were a separate classic library and are not shipped: use
[iterators](05-functions.md#iterators) and [async functions](12-dotnet.md#async-functions).

## Extension methods use `.:`

Classic Nemerle called extension methods (LINQ's, C#'s, or its own `this` parameters) with a plain dot. Now a plain
dot reaches only real members, and an extension is called with the extension dot `.:` or as a plain function with
the receiver first:

```nemerle,fail
using System.Linq;

def numbers = array[3, 1, 2];
System.Console.WriteLine(numbers.Max())
```

```text
`Max' is an extension, not a member of array[int]: reach it with the extension dot
```

```nemerle
using System.Linq;

def numbers = array[3, 1, 2];
System.Console.WriteLine(numbers.:Max());
System.Console.WriteLine(Enumerable.Min(numbers))
```

```text
3
1
```

Members of `list` itself (`xs.Map(f)`, `xs.Length`) are real members and keep the plain dot. Nemerle's own
extensions are declared with an `extension (receiver : T) { ... }` block and called as plain functions
([Extension methods](05-functions.md#extension-methods)).

## `def`, `mutable` and types

- `def b = a` names the same value, as it always has. `copy a` makes a separate frozen copy.
- A name can be bound again as either kind: `def x = 1; mutable x = x + 1;` works.
- A `mutable` without a type is no longer fixed to the type of its first value. The compiler follows the code and
  knows, at each point, the type or set of types it can have; a use must fit all of them or check first
  ([A mutable whose type changes](02-common-concepts.md#a-mutable-whose-type-changes)). `mutable x : T` keeps one type
  as before.
- `mutable x;` without a value is allowed; reading it before every path has assigned it is an error.
- A function's return type may be left out, also on top-level functions and class members; its return points decide
  it ([Functions that give several types](02-common-concepts.md#functions-that-give-several-types)).
- Top-level `def` bindings are lexical: a function written after `def x = 1` and before `def x = "one"` keeps seeing
  the first `x` ([Top-level code](07-files-and-modules.md#top-level-code)).

## New syntax

| Syntax | Meaning |
|---|---|
| `(T)x` | C#'s cast, the same as `x :> T` ([Types and inference](02-common-concepts.md#types-and-inference)) |
| `[1, 2, 3]` where an array, span or collection is expected | builds that type instead of a `list` ([Arrays](03-data.md#arrays)) |
| `x.:M()`, `x?.:M()` | extension call, null-safe extension call |
| `a[#1]`, `s[1 .. #1]` | index from the end, ranges (`System.Index`, `System.Range`) |
| `a >>> n`, `nameof(x)` | unsigned right shift, a name as a string |
| `async`, `await`, `await foreach`, `await using` | C#-style async ([Async functions](12-dotnet.md#async-functions)) |
| `#pragma indent` with a colon ending the line | indented blocks; the classic form without the colon still works ([Indented blocks](appendix-syntax.md#indented-blocks)) |
| `register`, `mask`, `export`, `extend`, `extension`, `hidden` | file modules ([Files are modules](07-files-and-modules.md)) |
| `grammar`, `space`, `scope`, dials | grammars in the language ([Grammars and spaces](10-grammars.md)) |
| `content` | a value of several types, written as a type |
| `pseudo T;` | generic names for the next declaration |
| `let x[Policy] : T`, `rule`, `copy`, `ref x` | ownership, snapshots and shared cells ([Common concepts](02-common-concepts.md#ownership-qualified-locals)) |
| `\ {...}`, `effect`, `perform`, `handle ... with` | effects and handlers ([Effects and handlers](15-effects.md)) |
| `<{ ... }>` | macro zones ([Macro zones](09-macros.md#macro-zones)) |

These words are contextual: they are keywords only where their syntax starts, so classic code that uses them as names
(`def copy = ...`, `def scope = ...`) still compiles. `mask` is the exception, a reserved word like `class`:

```nemerle,fail
def mask = 1;
```

```text
parse error near keyword `mask'
```

## Running programs

- Programs run on .NET 10. `ncc hello.n -out:hello.exe` also writes a small launcher, `hello` on Linux and macOS
  (on Windows the launcher is `hello.exe` and the program `hello.dll`); `-launcher-` writes the program alone
  ([Hello, world](01-getting-started.md#hello-world)). A project's `target` builds for older .NET, `netstandard`,
  .NET Framework and the platform workloads ([Targets](13-projects.md#targets)).
- A program needs `Nemerle.dll` beside it at run time; `ncc build` in a project copies it to `out/`.
- `.n` files can also run as scripts with `nscript run`, and `.ns` is the script format ([Scripts](11-scripts.md)).

## Classic behavior worth knowing

See [Logic in Nemerle and Neo-Nemerle](17-logic.md) for classic predicates and guards alongside
flow-sensitive typing in the revived compiler.

These are classic Nemerle and unchanged, but they surprise people coming from C#:

- `_ % 2 == 0` is not a predicate: the `_` makes a function of the nearest operator, `_ % 2`. Write `x => x % 2 == 0`.
- At the top of a file, `using (...)` always opens a namespace. A `using` statement for a resource goes inside a
  function or block.
- `a?.M` gives the default of `M`'s type when `a` is `null`: `0`, not `null`, for an `int` member.
- An overloaded method such as `Math.Max` works as a function value where the expected type picks the overload
  (`xs.FoldLeft(0, Math.Max)`), but `def f = Math.Max;` has nothing to pick with: write the type or a lambda.
- Variants and classes compare by reference with `==` unless they have `[StructuralEquality]`.
