# Introduction

Nemerle is a statically typed language for .NET. It mixes functional, object-oriented and imperative styles, infers
types for you, and has a macro system strong enough to add new syntax to the language. This book teaches the language
as it is in this revival: .NET 10, one module per file with optional logical registration, Nitra grammars built in,
and scripting through the same compiler.

## Who this book is for

You should know at least one programming language. You don't need to know C# or .NET. Where .NET details matter, the
book explains them.

## How to read it

The chapters build on each other. Chapters 1–8 cover the everyday language: values, functions, data, pattern matching,
classes, files and errors. Chapters 9–11 cover what makes Nemerle different: macros (with a tour of the standard
library and macros), grammars that extend the language, and scripts. Chapter 12 is about using .NET libraries and
being used from C#, including async functions, spans and older .NET targets. Chapter 13 covers named projects and
packaging; individual programs and scripts can also resolve local files without a project.

The last chapters cover what this revival adds on top of classic Nemerle and is still growing: effects and handlers,
and the ownership, snapshot and synchronization facilities with their current status. Everything in them is opt-in;
code that doesn't use them is ordinary Nemerle.

### Where to find what

| Topic | Where |
|---|---|
| `def` (rebinding), `mutable` (its type may change), `let` (affine, with an ownership policy) | [Three kinds of binding](02-common-concepts.md#three-kinds-of-binding) |
| A value of several types, `content` | [Values of several types](02-common-concepts.md#values-of-several-types) |
| Files as modules, `using`, `register`, visibility | [Files are modules](07-files-and-modules.md) |
| The standard macros, and classic names that changed | [The standard library and macros](16-standard-library.md) |
| Scripts, `import`, NuGet and DLL dependencies, the REPL, embedding | [Scripts](11-scripts.md) |
| Async functions, C# interop, targets | [Working with .NET](12-dotnet.md) |
| Effect contracts, regions, `perform` and `handle` | [Effects and handlers](15-effects.md) |
| Ownership policies, borrows, snapshots, synchronization | [Ownership-qualified locals](02-common-concepts.md#ownership-qualified-locals), [status](14-language-facilities.md) |
| Classic predicates and guards, contract macros, and proposed Hoare verification | [Logic in Nemerle and Neo-Nemerle](17-logic.md) |
| Moving classic Nemerle code | [Coming from classic Nemerle](appendix-classic.md) |

Runnable `nemerle` examples are compiled and run by `tests/check-book.py`, which compares their output with what the
book shows. The logic chapter also includes illustrative contract notation for a proposed feature.

## Conventions

Code looks like this:

```nemerle
System.Console.WriteLine("Hello from the book")
```

and its output like this:

```text
Hello from the book
```

When a file name matters, the example starts with a comment such as `// file: util/text.n`.
