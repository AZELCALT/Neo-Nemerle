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

Every example in this book is compiled and run by `tests/check-book.py`, and its output is compared with what the book
shows. If an example is here, it works on the current compiler.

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
