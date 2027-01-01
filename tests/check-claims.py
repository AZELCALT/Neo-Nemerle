#!/usr/bin/env python3
"""`fact { e }', `property { e }', `assume { e }' and `goal { e }': what each proves, what each rejects (and where the error is), and that
the words stay ordinary names everywhere else. A claim is checked in a plain compile, without -prove."""

import argparse
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--lean', help='a Lean 4 executable: cross-check the reports (optional)')
p.add_argument('--only', help='run only the cases whose names start with these (with commas)')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-claims-'))
print('Claim checks:', work, flush=True)
failed = []

SUM = 'Sum(n : int) : int { if (n <= 0) 0 else n + Sum(n - 1) }\n'
DOUBLE = 'Double(x : int) : int { x + x }\nHalf(x : int) : int { x / 2 }\n'
STACK = '''public class Stack
{
  items : array[int];
  mutable count : int;
  fact { items != null && 0 <= count && count <= items.Length }
  public this(size : int) { items = array(if (size < 0) 0 else size) }
  public Push(x : int) : bool { if (count < items.Length) { items[count] = x; count++; true } else false }
  public Pop() : int { if (count > 0) { count--; items[count] } else 0 }
}
Run() : void { def s = Stack(2); _ = s.Push(4); _ = s.Push(5); System.Console.WriteLine(if (!s.Push(6) && s.Pop() == 5) "ran" else "no") }
Run();
'''
PAIR = '''public class P
{
  mutable lo : int; mutable hi : int; mutable other : P;
  fact { lo <= hi }
  public Set(a : int, b : int) : void { when (a <= b) { %s } }
  static Look(p : P) : void { System.Console.WriteLine(p.lo) }%s
  public Other(p : P) : void { other = p }
}
Run() : void { System.Console.WriteLine("ran") }
Run();
'''
BOX = '''using Nemerle.Imperative;
using System.Collections.Generic;
public class A
{
  public mutable lo : int; public mutable hi : int;
  fact { lo <= hi }
  Look() : void { System.Console.WriteLine(lo) }
  %s
}
%s'''
RUN = 'Run() : void { System.Console.WriteLine("ran") }\nRun();\n'

# (name, source, expected): None compiles and runs; a list must all be in the error
APART = '''rule W { exclusive; }
rule R { shared; }
sealed class C { public mutable N : int; public mutable M : int; public mutable Next : C; }
module G { public mutable It : C = C(); }
Tick(t[W] : C) : void { when (t.N < 100) t.N = t.N + 1; }
Global(t[W] : C) : void { t.N = 1; G.It.N = 5; }
Chain(t[W] : C, o : C) : void { t.N = 1; when (o.Next != null) o.Next.N = 5; }
Pick(t[W] : C, o : C) : void { mutable u = o; when (t.N > 0) u = o; u.N = 5; }
Rec(a[W] : C, b[W] : C, n : int) : void { when (n > 0) { a.N = 5; Rec(b, a, n - 1) } }
Second(a[W] : C, b[W] : C) : void { b.N = 5; when (a.N < 0) a.N = 0 }
Deep(a[W] : C, b[W] : C) : void { Second(b, a) }
Apply(t[W] : C, f : void -> void) : void { t.N = 1; f() }
Set(a : array[int], i : int) : void { when (a != null && 0 <= i && i < a.Length) a[i] = 7; }
subtype P : int [range 10 .. 20];
'''
ITSELF = '''class C
{
  public mutable N : int;
  public static Set(c : C, d : C, k : int) : void
    [requires c != null && d != null, ensures c.N == 5]
  { when (k > 0) { Set(d, c, k - 1); %s } c.N = 5 }
}
module M
{
  G(n : int) : int
    [requires n >= 0 && n < 100, ensures value >= n]
  {
    if (n == 0) 0 else { def r = G(n - 1); %s; r + 1 }
  }
  public Main() : void { C.Set(C(), C(), 1); _ = G(3); System.Console.WriteLine("ran") }
}
'''
DOTTED = 'sealed class C { public mutable N : int; }\nmodule E { public Plus(this x : int, y : int) : int { x + y } }\nChange(c : C) : int { c.N = 5; 1 }\n'
DIVIDE = 'D(a : int, b : int) : int { a / b }\nR(a : int, b : int) : int { a % b }\n'
IMP = 'using Nemerle.Imperative;\n'
ID = 'private Id(n : int) : int { int.Parse(n.ToString()) }\n'
DIV = 'Div(a : int, b : int) : int {\n  assume { b > 0 }\n  fact { b >= 1 }\n  a / b\n}\n'
CASES = [
    # property: every value of its names
    ('property-code', DOUBLE + 'property { Double(x) == 2 * x }\n' + RUN, None),
    ('property-inverse', DOUBLE + 'property { Half(Double(x)) == x }\n' + RUN, None),
    ('property-computed', SUM + 'property { Sum(10) == 55 }\n' + RUN, None),
    ('property-induction', SUM + 'property { Sum(x) >= 0 }\n' + RUN, None),
    ('property-false', DOUBLE + 'property { Double(x) > x }\n' + RUN, ['main.n:3:', 'property', 'does not hold', 'x = 0']),
    ('property-computed-false', SUM + 'property { Sum(10) == 54 }\n' + RUN, ['main.n:2:', 'does not hold']),
    ('property-false-later', SUM + 'property { Sum(x) <= 20 }\n' + RUN, ['main.n:2:', 'it is false for x = 7']),
    ('property-in-class', 'public class A { public static Twice(x : int) : int { x + x }\n property { Twice(x) == x + x }\n}\n' + RUN, None),
    ('property-in-method', DOUBLE + 'F(n : int) : int { property { Double(x) == 2 * x } n }\nRun() : void { System.Console.WriteLine(if (F(3) == 3) "ran" else "no") }\nRun();\n', None),
    ('property-several', DOUBLE + 'property { Double(x) == 2 * x; Double(x) - x == x }\n' + RUN, None),
    ('property-used', SUM + 'property { Sum(x) >= 0 }\nF(n : int) : int { def s = Sum(n); fact { s >= 0 } s }\nRun() : void { System.Console.WriteLine(if (F(3) == 6) "ran" else "no") }\nRun();\n', None),
    # fact: holds there and to the end of its block
    ('fact-holds', 'F(n : int) : int { def m = if (n < 0) 0 else n; fact { m >= 0 } m }\nRun() : void { System.Console.WriteLine(if (F(-2) == 0) "ran" else "no") }\nRun();\n', None),
    ('fact-unknown', 'F(n : int) : int { fact { n >= 0 } n }\n' + RUN, ['main.n:1:', 'the fact', 'n = -1']),
    ('fact-broken-by-write', 'F(n : int) : int {\n  mutable m = 1;\n  fact { m >= 1 }\n  m = 0;\n  n\n}\n' + RUN, ['main.n:4:', 'this may break the fact', 'line 3']),
    ('fact-kept', 'F(n : int) : int {\n  mutable m = 1;\n  fact { m >= 1 }\n  m = 5;\n  m = m - 1;\n  if (n == m) m else 7\n}\n' + RUN, None),
    ('fact-ends-with-block', 'F(n : int) : int {\n  mutable m = 1;\n  when (n > 0) { fact { m >= 1 } m = 2; }\n  m = 0;\n  m\n}\n' + RUN, None),
    ('fact-loop', 'F(n : int) : int {\n  mutable i = 0;\n  fact { i >= 0 }\n  while (i < n) { i = i + 1 }\n  i\n}\n' + RUN, None),
    ('fact-undefined-name', 'F(n : int) : int { fact { q > 0 } n }\n' + RUN, ["`q' is defined here"]),
    ('fact-in-lambda', 'F(n : int) : int { def g(k) { fact { k > 0 } k } g(n) }\n' + RUN, ['cannot prove']),
    # assume: false for some input, or not decided
    ('assume-false', DOUBLE + 'assume { Double(x) < 100 }\n' + RUN, ['main.n:3:', 'the assumption', 'x = 100']),
    ('assume-open', 'F(a : int, b : int) : int requires a > 0 && a < 1000 && b > 0 && b < 1000 { def c = a * b; assume { c != 999983 } c }\n' + RUN, None),
    ('property-and', SUM + 'property { Sum(x) >= 0 && Sum(x) >= 0 - 1 }\n' + RUN, None),
    # what must never be accepted
    ('no-endless-self', 'Bad(n : int) : int { Bad(n) + 1 }\nproperty { Bad(x) == 0 }\n' + RUN, ['main.n:2:', 'can never be evaluated']),
    ('no-endless-up', 'Up(n : int) : int { Up(n + 1) }\nproperty { Up(x) == 5 }\n' + RUN, ['main.n:2:', 'cannot prove']),
    ('no-negative-side', 'S(n : int) : int { if (n == 0) 0 else S(n - 1) + 1 }\nproperty { S(x) >= 0 && x > -5000 }\n' + RUN, ['main.n:2:']),
    ('no-rare-value', 'G(n : int) : int { if (n == 123457) 1 else 0 }\nproperty { G(x) == 0 }\n' + RUN, ['main.n:2:', 'x = 123457']),
    ('no-circle', 'H(n : int) : int { if (n <= 0) 1 else H(n - 1) }\nproperty { H(x) == 0 }\nproperty { H(x) == 0 }\n' + RUN, ['main.n:2:', 'main.n:3:']),
    ('no-closure-write', 'F(n : int) : int { mutable m = 1; fact { m >= 1 } def g() : void { m = 0 } g(); m + n }\n' + RUN, ['main.n:1:']),
    ('no-loop-write', 'F(n : int) : int {\n mutable i = 5;\n fact { i >= 0 }\n while (i > n) { i = i - 1 }\n i\n}\n' + RUN, ['main.n:4:', 'may break']),
    # unchecked arithmetic is the number it wraps to
    ('no-unchecked', 'using Nemerle.Imperative;\nW(n : int) : int { unchecked { n + 1 } }\nproperty { W(x) > x }\n' + RUN, ['main.n:3:', 'x = 2147483647']),
    ('no-unchecked-in-claim', 'using Nemerle.Imperative;\nproperty { (unchecked { x - 1 }) < x }\n' + RUN, ['main.n:2:', 'x = -2147483648']),
    ('no-unchecked-in-fact', 'using Nemerle.Imperative;\nF(n : int) : int { def m = unchecked { n + 1 }; fact { m > n } m }\n' + RUN, ['main.n:2:', 'the fact']),
    ('unchecked-wraps', 'using Nemerle.Imperative;\nW(n : int) : int { unchecked { n + 1 } }\nproperty { W(2147483647) == -2147483648 }\n'
     'property { W(x) > x || x == 2147483647 }\nproperty { x == 2147483647 || W(x) == x + 1 }\n' + RUN, None),
    # (a claim about every value must be one that can be computed for every value)
    ('no-unchecked-overflow', 'using Nemerle.Imperative;\nW(n : int) : int { unchecked { n + 1 } }\nproperty { W(x) == x + 1 }\n' + RUN, ['main.n:3:', 'x = 2147483647']),
    ('no-uncomputable', 'F(x : int) : int { x }\nproperty { F(x) <= x + 1 }\n' + RUN, ['main.n:2:', 'cannot be computed', 'x = 2147483647']),
    # (a claim in a function takes nothing from it: other claims may still call it)
    ('fact-in-called', 'A(x : int) : int { fact { x == x }; x }\nB(x : int) : int { fact { A(x) == x }; x }\nproperty { A(x) == x }\n' + RUN, None),
    # (a property and a fact do not hold each other up)
    ('no-fact-circle', 'A(x : int) : int { fact { B(x) >= 0 }; x }\nB(x : int) : int { A(x) }\nproperty { A(x) >= 0 }\n' + RUN, ['main.n:3:', 'main.n:1:', 'x = -1']),
    # (functions that call each other, one of them unlike the others)
    ('no-calls-around', 'using Nemerle.Imperative;\nA(x : int) : int { if (x <= 0) 0 else B(x - 1) }\nB(x : int) : int { if (x <= 0) 0 else { when (x == 1000) System.Console.WriteLine("b"); A(x - 1) } }\nproperty { A(3) == 0 }\nproperty { B(4) == 0 }\n' + RUN, ['main.n:4:', 'cannot prove']),
    # (an object given may be null, also to a function outside a class)
    ('no-null-parameter', 'class Q { public mutable v : int; public this() {} }\nF(p : Q) : void { fact { p.v == 0 || p.v != 0 }; }\n' + RUN, ['main.n:2:', 'cannot prove']),
    # (division by a number not known here: rounded toward zero, and by 0 or -2147483648 / -1 it gives nothing)
    ('divide', DIVIDE + 'property { a <= 0 || b <= 1 || D(a, b) < a }\nproperty { b <= 0 || a < 0 || R(a, b) < b && R(a, b) >= 0 }\n'
     'property { b <= 0 || a > 0 || R(a, b) <= 0 }\nproperty { b < 3 || a <= b || D(a, b) > 0 }\nproperty { D(a, -3) == 0 - D(a, 3) }\n'
     'F(a : int, b : int) : void { when (b > 0 && a >= 0) { def q = a / b; fact { q <= a && q >= 0 }; fact { a % b < b }; fact { a / b == q } } }\n' + RUN, None),
    # (a loop whose condition reads a field of an object that is passed in)
    ('loop-other-object', 'class Counter { public mutable Count : int; }\n'
     'Fill(counter : Counter, limit : int) : void { while (counter.Count < limit) { counter.Count = counter.Count + 1; } fact { counter.Count >= limit } }\n' + RUN, None),
    ('no-loop-other-object', 'class Counter { public mutable Count : int; }\n'
     'Fill(counter : Counter, limit : int) : void { while (counter.Count < limit) { counter.Count = counter.Count + 1; } fact { counter.Count == limit } }\n' + RUN, ['main.n:2:']),
    # (which object a call or a loop writes: one the ownership rules keep apart from it stays as it was)
    ('apart-tick', APART + 'Work(c[W] : C, s[R] : C) : void { def was = s.N; Tick(c); fact { s.N == was } }\n' + RUN, None),
    ('apart-tick-plain', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; Tick(c); fact { s.N == was } }\n' + RUN, None),
    ('apart-tick-other-field', APART + 'Work(c[W] : C, s[R] : C) : void { def was = c.M; Tick(c); fact { c.M == was } }\n' + RUN, None),
    ('no-apart-tick-self', APART + 'Work(c[W] : C, s[R] : C) : void { def was = c.N; Tick(c); fact { c.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-two-plain', APART + 'Work(c : C, s : C) : void { def was = s.N; c.N = 7; fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-global', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; Global(c); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-chain', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; Chain(c, s); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-pick', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; Pick(c, s); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-rec', APART + 'Work(c[W] : C, s[W] : C) : void { def was = s.N; Rec(c, s, 2); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-second', APART + 'Work(c[W] : C, s[W] : C) : void { def was = s.N; Second(c, s); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-second', APART + 'Work(c[W] : C, s[W] : C, q[W] : C) : void { def was = q.N; Second(c, s); fact { q.N == was } }\n' + RUN, None),
    ('no-apart-deep', APART + 'Work(c[W] : C, s[W] : C) : void { def was = c.N; Deep(c, s); fact { c.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-apply', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; Apply(c, () => s.N = 9); fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-loop', APART + 'Work(c[W] : C, s[R] : C) : void { def was = s.N; mutable i = 0; while (i < 5) { c.N = i; i = i + 1 } fact { s.N == was } }\n' + RUN, None),
    ('apart-loop-call', APART + 'Work(c[W] : C, s[R] : C) : void { def was = s.N; mutable i = 0; while (i < 5) { Tick(c); i = i + 1 } fact { s.N == was } }\n' + RUN, None),
    ('no-apart-loop-mut', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; mutable u = s; mutable i = 0; while (i < 2) { u.N = 5; u = s; i = i + 1 } fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-loop-chain', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; mutable i = 0; while (i < 2) { when (s.Next != null) s.Next.N = 5; i = i + 1 } fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-loop-global', APART + 'Work(c[W] : C, s : C) : void { def was = s.N; mutable i = 0; while (i < 2) { G.It.N = 5; c.N = 1; i = i + 1 } fact { s.N == was } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-idx', APART + 'Work(a : array[int], i : int, j : int) : void { when (a != null && 0 <= i && i < a.Length && 0 <= j && j < a.Length) { def was = a[j]; a[i] = 7; fact { a[j] == was } } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-idx', APART + 'Work(a : array[int], i : int, j : int) : void { when (a != null && 0 <= i && i < a.Length && 0 <= j && j < a.Length && i != j) { def was = a[j]; a[i] = 7; fact { a[j] == was } } }\n' + RUN, None),
    ('no-apart-idx-cond', APART + 'Work(a : array[int], i : int, j : int) : void { when (a != null && 0 <= i && i < a.Length && 0 <= j && j < a.Length) { def was = a[j]; a[i] = 7; fact { i == j || a[j] == was } fact { a[j] == was } } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-idx-cond', APART + 'Work(a : array[int], i : int, j : int) : void { when (a != null && 0 <= i && i < a.Length && 0 <= j && j < a.Length) { def was = a[j]; a[i] = 7; fact { i == j || a[j] == was } fact { i != j || a[j] == 7 } } }\n' + RUN, None),
    ('no-apart-idx-branch', APART + 'Work(a : array[int], i : int, j : int, k : int) : void { when (a != null && 0 <= i && i < a.Length && 0 <= j && j < a.Length) { def was = a[j]; a[i] = 7; mutable r = 0; if (i != j) r = a[j] else r = a[j]; fact { r == was } } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('no-apart-arr-call', APART + 'Work(a : array[int]) : void { when (a != null && a.Length > 2) { def was = a[1]; Set(a, 1); fact { a[1] == was } } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-sub', APART + 'Work(x : P) : void { fact { x.Value >= 10 && x.Value <= 20 } }\n' + RUN, None),
    ('no-apart-sub', APART + 'Work(x : P) : void { fact { x.Value <= 19 } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('apart-sub-put', APART + 'Work(x : int) : void { when (x > 12 && x < 15) { def y : P = x; fact { y.Value == x } } }\n' + RUN, None),
    ('apart-sub-unset', APART + 'Work(n : int) : void { def y = array(3) : array[P]; fact { y[0].Value >= 10 } }\n' + RUN, None),
    ('no-apart-sub-put', APART + 'Work(x : int) : void { when (x > 12 && x < 15) { def y : P = x; fact { y.Value == 13 } } }\n' + RUN, ['main.n:15:', 'cannot prove']),
    ('requires-ranges', 'Area(w : int, h : int) : int\n  [requires 0 <= w && w <= 1000 && 0 <= h && h <= 1000]\n{ def r = w * h; fact { r <= 1000000 }; r }\n'
     'Grow(x : int, y : int) : void { when (x >= 3 && x <= 1000 && y >= x && y <= 1000) { fact { x * y >= 9 } } }\n'
     'Sums(a : int, b : int) : void { when (a >= -1000 && a <= 1000 && b >= -1000 && b <= 1000) { fact { (a + b) * (a + b) == a * a + 2 * a * b + b * b } } }\n' + RUN, None),
    ('no-requires-ranges', 'Area(w : int, h : int) : int\n  [requires 0 <= w && w <= 1000 && 0 <= h && h <= 1001]\n{ def r = w * h; fact { r <= 1000000 }; r }\n' + RUN, ['main.n:4:', 'cannot prove']),
    # (the value before `.:' is a part of the call: what it does counts, and the function is given it)
    ('dotted', DOTTED + 'Work(c : C, x : int) : void { when (c != null && x > 0 && x < 9) { def r = Change(c).:Plus(x); fact { r == x + 1 } } }\n' + RUN, None),
    ('no-dotted-change', DOTTED + 'Work(c : C) : void { when (c != null && c.N == 1) { def r = Change(c).:Plus(2); fact { c.N == 1 } System.Console.WriteLine(r) } }\n' + RUN, ['main.n:4:', 'cannot prove']),
    # (a method that calls itself: its names are the caller's too, and what it promises is about what it was given)
    ('itself', ITSELF % ('fact { d.N == 5 }', 'fact { r >= n - 1 }'), None),
    ('no-itself-object', ITSELF % ('fact { c.N == 5 }', 'fact { r >= n - 1 }'), ['main.n:7:', 'cannot prove']),
    ('no-itself-number', ITSELF % ('fact { d.N == 5 }', 'fact { r >= n }'), ['main.n:14:', 'cannot prove']),
    ('no-dotted-value', DOTTED + 'Work(x : int) : void { when (x > 0 && x < 9) { def r = x.:Plus(2); fact { r == 2 } } }\n' + RUN, ['main.n:4:', 'cannot prove']),
    ('no-divide-up', DIVIDE + 'property { b == 0 || D(a, b) <= a }\n' + RUN, ['main.n:3:', 'a = -1']),
    ('no-divide-sign', DIVIDE + 'property { b <= 0 || R(a, b) >= 0 }\n' + RUN, ['main.n:3:', 'false for', 'a = -1']),
    ('no-divide-back', DIVIDE + 'property { b <= 0 || a <= 0 || D(a, b) * b == a }\n' + RUN, ['main.n:3:', 'false for']),
    ('no-divide-zero', 'F(a : int, b : int) : void { fact { a / b == a / b } }\n' + RUN, ['main.n:1:', 'division by zero', 'b = 0']),
    ('no-divide-least', 'F(a : int, b : int) : void { when (b != 0) { fact { a / b <= 2147483647 } } }\n' + RUN, ['main.n:1:', 'a = -2147483648, b = -1']),
    ('unchecked-inverse', 'using Nemerle.Imperative;\nAdd(n : int) : int { unchecked { n + 100 } }\nSub(n : int) : int { unchecked { n - 100 } }\nproperty { Sub(Add(x)) == x }\n' + RUN, None),
    ('unchecked-product', 'using Nemerle.Imperative;\nproperty { (unchecked { x * 1000003 }) <= 2147483647 }\n' + RUN, None),
    ('no-unchecked-product', 'using Nemerle.Imperative;\nproperty { (unchecked { x * 3 }) == 0 || x != 0 }\nproperty { (unchecked { x * 1000003 }) >= x || x < 0 }\n' + RUN, ['main.n:3:']),
    # every integer size: its own range, stopping or wrapping, mixed and cast
    ('sizes-ranges', 'property { (a : byte) >= 0 && a <= 255; (b : sbyte) >= -128; (c : short) <= 32767; (d : ushort) <= 65535; (e : uint) <= 4294967295U; (f : ulong) >= 0UL }\n' + RUN, None),
    ('no-size-range', 'property { (a : byte) < 255 }\n' + RUN, ['a = 255']),
    ('no-size-ulong', 'property { (a : ulong) < 18446744073709551615UL }\n' + RUN, ['a = 18446744073709551615']),
    ('mixed-widths', 'Sum(a : int, b : int) : long { (a :> long) + b }\nproperty { Sum(x, y) == Sum(y, x); Sum(x, x) >= -4294967296L }\n' + RUN, None),
    ('cast-checked', 'Low(n : int) : byte { n :> byte }\nproperty { Low(x) >= 0; Low(x) == x }\n' + RUN, None),
    ('cast-unchecked', 'using Nemerle.Imperative;\nLow(n : int) : byte { unchecked { n :> byte } }\nproperty { Low(x) <= 255; Low(300) == 44; Low(-1) == 255 }\n' + RUN, None),
    ('no-cast-unchecked', 'using Nemerle.Imperative;\nLow(n : int) : byte { unchecked { n :> byte } }\nproperty { Low(x) == x }\n' + RUN, ['main.n:3:', 'x = ']),
    ('unchecked-uint', 'using Nemerle.Imperative;\nNext(n : uint) : uint { unchecked { n + 1U } }\nproperty { Next(4294967295U) == 0U; Next(x) > x || x == 4294967295U }\n' + RUN, None),
    ('no-unchecked-uint', 'using Nemerle.Imperative;\nNext(n : uint) : uint { unchecked { n + 1U } }\nproperty { Next(x) > x }\n' + RUN, ['x = 4294967295']),
    ('unchecked-ulong', 'using Nemerle.Imperative;\nNext(n : ulong) : ulong { unchecked { n + 1UL } }\nproperty { Next(18446744073709551615UL) == 0UL }\n' + RUN, None),
    ('sign-change', 'using Nemerle.Imperative;\nBits(n : int) : uint { unchecked { n :> uint } }\nproperty { Bits(-1) == 4294967295U; Bits(x) == x || x < 0 }\n' + RUN, None),
    ('negate', 'Neg(n : int) : int { -n }\nproperty { Neg(Neg(x)) == x }\n' + RUN, None),
    ('no-negate', 'using Nemerle.Imperative;\nNeg(n : int) : int { unchecked { -n } }\nproperty { Neg(x) != x || x == 0 }\n' + RUN, ['x = -2147483648']),
    # (an element has its type's range; small types compute in 32 bits and are cut to size when stored)
    ('byte-array', 'F(a : array[byte], i : int) : int { if (i >= 0 && i < a.Length) { def b : int = a[i]; fact { b <= 255 } b + 1 } else 0 }\n' + RUN, None),
    ('int-array-to-long', 'F(a : array[int], i : int) : long { if (i >= 0 && i < a.Length) { def b : long = a[i]; fact { b <= 2147483647L } b * 2L } else 0L }\n' + RUN, None),
    ('small-stored', 'Inc(x : byte) : byte { x + 1b }\nproperty { Inc(255b) == 0b; Inc(x) == x + 1b || x == 255b }\n' + RUN, None),
    ('no-small-stored', 'Inc(x : byte) : byte { x + 1b }\nproperty { Inc(x) > x }\n' + RUN, ['x = 255']),
    ('small-uncut', 'Add(x : byte, y : byte) : int { x + y }\nproperty { Add(255b, 255b) == 510; (x : byte) + 1b > x }\n' + RUN, None),
    ('small-product', 'Mul(x : ushort, y : ushort) : int { x * y }\nproperty { Mul(65535, 65535) == -131071 }\n' + RUN, None),
    ('no-small-product', 'Mul(x : ushort, y : ushort) : int { x * y }\nproperty { Mul(x, y) >= 0 }\n' + RUN, ['x = 65535']),
    ('small-negate', 'Neg(x : sbyte) : sbyte { -x }\nproperty { Neg(-128) == -128 }\n' + RUN, None),
    ('small-not', 'Not(x : byte) : int { ~x }\nproperty { Not(255b) == -256; Not(x) == -1 - x }\n' + RUN, None),
    # floats: NaN, infinity, rounding, casts
    ('float-order', 'property { (x : float) < 1.0f || x >= 1.0f || x != x }\nproperty { (a : double) >= b || !(a >= b) }\n' + RUN, None),
    ('no-float-order', 'property { (x : float) < 1.0f || x >= 1.0f }\n' + RUN, ['x = NaN']),
    ('no-float-reflexive', 'property { (x : double) == x }\n' + RUN, ['x = NaN']),
    ('float-constants', 'property { 0.1 + 0.2 != 0.3; 0.1 + 0.2 > 0.3; 0.5 + 0.25 == 0.75 }\n' + RUN, None),
    ('no-float-tenths', 'property { 0.1 + 0.2 == 0.3 }\n' + RUN, ['main.n:1:']),
    ('float-clamp', 'Clamp(v : float) : float { if (v >= 0.0f) { if (v <= 1.0f) v else 1.0f } else 0.0f }\nproperty { Clamp(x) >= 0.0f; Clamp(x) <= 1.0f }\n' + RUN, None),
    ('no-float-clamp', 'Clamp(v : float) : float { if (v < 0.0f) 0.0f else if (v > 1.0f) 1.0f else v }\nproperty { Clamp(x) >= 0.0f }\n' + RUN, ['x = NaN']),
    ('float-average', 'Mid(a : float, b : float) : float { if (a >= 0.0f && a <= 1.0f && b >= 0.0f && b <= 1.0f) (a + b) * 0.5f else 0.0f }\nproperty { Mid(x, y) >= 0.0f; Mid(x, y) <= 1.0f }\n' + RUN, None),
    ('float-add-order', 'property { !((a : double) >= 0.0 && (b : double) >= 0.0) || a + b >= a }\n' + RUN, None),
    ('no-float-add', 'property { !((a : float) > 0.0f && a < 1.0E30f) || a + 1.0f > a }\n' + RUN, ['main.n:1:']),
    ('no-float-overflow', 'property { !((a : float) >= 0.0f && a <= 3.4E38f) || a + a < 3.4E38f }\n' + RUN, ['a = ']),
    ('float-divide', 'Part(a : float, b : float) : float { if (a >= 0.0f && a <= 1.0f && b >= 1.0f && b <= 1.0E6f) a / b else 0.0f }\nproperty { Part(x, y) >= 0.0f; Part(x, y) <= 1.0f }\n' + RUN, None),
    ('no-float-divide', 'Part(a : float, b : float) : float { a / b }\nproperty { Part(x, y) == Part(x, y) }\n' + RUN, ['x = 0.0, y = 0.0']),
    ('fact-with-contract', 'F(a : int) : int requires a >= 0 && a < 9 ensures value > 0 { fact { a + 1 > a } a + 1 }\n' + RUN, None),
    ('no-fact-with-contract', 'F(a : int) : int requires a >= 0 && a < 9 ensures value > 0 { fact { a > 0 } a + 1 }\n' + RUN, ['the fact']),
    ('not-in-claims', 'property { !(x > 3) || x >= 4 }\n' + RUN, None),
    ('no-not-in-claims', 'property { !(x > 3) }\n' + RUN, ['x = ']),
    ('float-infinity', 'property { (a : double) + double.PositiveInfinity > a || a != a || a >= double.MaxValue || a <= double.MinValue }\n' + RUN, None),
    ('no-float-infinity', 'property { (a : double) - b == a - b }\n' + RUN, ['main.n:1:']),
    ('float-cast', 'Cell(x : float) : int { if (x >= 0.0f && x < 100.0f) x :> int else 0 }\nproperty { Cell(x) >= 0; Cell(x) <= 99 }\n' + RUN, None),
    ('float-from-int', 'property { ((n : int) :> double) >= -2147483648.0 }\nproperty { ((n : int) :> double) == ((n : int) :> double) }\n' + RUN, None),
    ('no-float-from-int', 'property { ((n : int) :> float) <= 2147483647.0 && (n :> float) :> double == n :> double }\n' + RUN, ['main.n:1:']),
    ('float-array', 'F(a : array[float], i : int) : float { if (i >= 0 && i < a.Length) { def v = a[i]; if (v >= 0.0f && v <= 1.0f) { fact { v + 1.0f <= 2.0f } v } else 0.0f } else 0.0f }\n' + RUN, None),
    ('unchecked-long', 'using Nemerle.Imperative;\nW(n : long) : long { unchecked { n + 1L } }\nproperty { W(x) > x || x == 9223372036854775807L }\n' + RUN, None),
    ('no-effects', 'public mutable c : int = 0;\nNext() : int { c = c + 1; c }\nproperty { Next() == Next() }\n' + RUN, ['main.n:3:', 'cannot prove the property']),
    # fact in a class: every object keeps it, whenever other code can see it
    ('class-fact', STACK, None),
    ('class-default', 'public class A { mutable b : int; fact { b >= 0 }\n public Up() : void { when (b < 100) b = b + 1 } }\n' + RUN, None),
    ('class-default-false', 'public class A { mutable b : int; fact { b > 0 }\n public Get() : int { b } }\n' + RUN, ['main.n:1:', 'may break the fact `b > 0']),
    ('class-initializer', 'public class A { mutable b : int = 3; fact { b > 0 }\n public Up() : void { when (b < 100) b++ } }\n' + RUN, None),
    ('class-initializer-false', 'public class A { mutable b : int = 0 - 3; fact { b > 0 }\n public Get() : int { b } }\n' + RUN, ['may break the fact']),
    ('class-write', 'public class A { mutable b : int; fact { b >= 0 }\n public Set(n : int) : void {\n  b = n\n } }\n' + RUN, ['main.n:3:', 'may break the fact `b >= 0', 'n = -1']),
    ('class-write-guarded', 'public class A { mutable b : int; fact { b >= 0 }\n public Set(n : int) : void { if (n < 0) b = 0 else b = n } }\n' + RUN, None),
    ('class-between', PAIR % ('lo = a; hi = b', ''), None),
    ('class-call-between', PAIR % ('lo = a; Look(this); hi = b', ''), ['may break the fact', '`Look\' is called']),
    ('class-throw-between', PAIR % ('lo = a; when (b == 7) throw System.Exception("no"); hi = b', ''), ['may break the fact `lo <= hi']),
    ('class-stop-between', PAIR % ('lo = a; hi = a + (b - a)', ''), ['may break the fact', 'may stop']),
    ('class-return-between', 'using Nemerle.Imperative;\n' + PAIR % ('lo = a; when (b == 7) return; hi = b', ''), ['may break the fact']),
    ('class-caught', PAIR % ('try { lo = a; hi = b / (a - 3) } catch { | _ is System.Exception => () }', ''), ['may break the fact']),
    ('class-finally', PAIR % ('try { Look(this) } finally { lo = a; hi = b }', ''), None),
    ('class-loop', 'public class A { mutable b : int; fact { b >= 0 && b <= 100 }\n public Up(n : int) : void { mutable i = 0; while (i < n) { when (b < 100) b++; i++ } } }\n' + RUN, None),
    ('class-loop-false', 'public class A { mutable b : int; fact { b >= 0 && b <= 100 }\n public Up(n : int) : void { mutable i = 0; while (i < n) { b++; i++ } } }\n' + RUN, ['may break the fact']),
    ('class-lambda', 'public class A { mutable b : int; fact { b >= 0 }\n public Up(n : int) : void -> void { () => { b = n } } }\n' + RUN, ['may break the fact']),
    ('class-outside', 'public class A { public mutable B : int; fact { B >= 0 } }\nPoke(a : A, n : int) : void {\n  a.B = n\n}\n' + RUN, ['main.n:3:', 'may break the fact']),
    ('class-outside-guarded', 'public class A { public mutable B : int; fact { B >= 0 } }\nPoke(a : A, n : int) : void { when (n >= 0) a.B = n }\nDrop(a : A) : void { when (a.B > 0) a.B = a.B - 1 }\n' + RUN, None),
    ('class-two-objects', PAIR % ('def o = other; lo = a; o.lo = 0 - 5; hi = b', ''), ['may break the fact']),
    ('class-same-object', 'public class A { public mutable Lo : int; public mutable Hi : int; fact { Lo <= Hi } }\nF(a : A, b : A) : void {\n  def h = b.Hi;\n  a.Hi = a.Lo;\n  b.Lo = h;\n}\n' + RUN, ['main.n:5:', 'may break the fact']),
    ('class-ref', 'public class A { mutable b : int; fact { b >= 0 }\n static Set(x : ref int) : void { x = 0 - 1 }\n public Go() : void { Set(ref b) } }\n' + RUN, ['main.n:3:', 'by reference']),
    ('class-private-setter', 'public class A { public B : int { get; private set; }\n fact { B >= 0 }\n public Set(n : int) : void { when (n > 0) B = n } }\n' + RUN, None),
    ('class-private-setter-false', 'public class A { public B : int { get; private set; }\n fact { B >= 0 }\n public Set(n : int) : void { B = n } }\n' + RUN, ['main.n:3:', 'may break the fact']),
    ('class-public-setter', 'public class A { public B : int { get; set; }\n fact { B >= 0 }\n}\n' + RUN, ['may break the fact']),
    ('class-subclass', 'public class A { protected mutable b : int; fact { b >= 0 } }\npublic class C : A { public Set(n : int) : void {\n  b = n\n} }\n' + RUN, ['main.n:3:', 'may break the fact']),
    ('class-constructor-escape', 'public class A { mutable b : int; fact { b > 0 }\n public this() { Look(this); b = 1 }\n static Look(a : A) : void { System.Console.WriteLine(a.b) } }\n' + RUN, ['may break the fact', '`Look\' is called']),
    ('class-constructor-loop', 'public class A { mutable b : int; fact { b > 0 }\n public this(n : int) { mutable s = 0; foreach (i in [1, 2, n]) s = if (i > s) i else s; b = if (s > 0) s else 1 } }\n' + RUN, None),
    ('class-two-constructors', 'public class A { mutable b : int; fact { b > 0 }\n public this(n : int) { b = if (n > 0) n else 1 }\n public this() { this(4) }\n public Up() : void { when (b < 9) b++ } }\n' + RUN, None),
    ('class-null', 'public class A { mutable s : string; fact { s != null }\n public this(t : string) { s = if (t == null) "" else t }\n public Size() : int { s.Length } }\n' + RUN, None),
    ('class-null-false', 'public class A { mutable s : string; fact { s != null }\n public this(t : string) { s = t } }\n' + RUN, ['may break the fact']),
    ('class-float', 'public class A { mutable r : double; fact { r >= 0.0 && r <= 1.0 }\n public Set(x : double) : void { when (x >= 0.0 && x <= 1.0) r = x } }\n' + RUN, None),
    ('class-float-nan', 'public class A { mutable r : double; fact { r >= 0.0 }\n public Set(x : double) : void { r = if (x < 0.0) 0.0 else x } }\n' + RUN, ['main.n:2:', 'may break the fact']),
    ('class-byte', 'using Nemerle.Imperative;\npublic class A { mutable r : byte; fact { r <= 200 }\n public Up() : void { when (r < 200) r = (r + 1) :> byte } }\n' + RUN, None),
    ('class-static', 'public class A { static mutable q : int = 4; fact { q > 0 }\n public static Set(n : int) : void { when (n > 0) q = n } }\n' + RUN, None),
    ('class-static-false', 'public class A { static mutable q : int = 4; fact { q > 0 }\n public static Set(n : int) : void { q = n } }\n' + RUN, ['main.n:2:', 'may break the fact']),
    ('class-undefined-name', 'public class A { mutable b : int; fact { b >= z } }\n' + RUN, ["`z' is defined here"]),
    ('class-other-object', 'public class A { mutable b : int; mutable a : A; fact { a.b >= 0 }\n public Set(n : int, x : A) : void { b = n; a = x } }\n' + RUN, ['cannot prove the fact']),
    ('class-struct', 'public struct A { public mutable B : int; fact { B >= 0 } }\n' + RUN, ['cannot prove the fact', 'struct']),
    # (every way a write, a call or an exit can hide)
    ('class-no-me', BOX % ('public M(a : int) : void { def me = this; me.hi = 100; me.lo = a }', '') + RUN, ['the fact']),
    ('class-no-me2', BOX % ('public M(a : int) : void { def me = this; lo = hi; me.lo = a; hi = 2147483647; me.hi = 0 }', '') + RUN, ['the fact']),
    ('class-no-swap', BOX % ('public M() : void { lo <-> hi }', '') + RUN, ['the fact']),
    ('class-no-tuple', BOX % ('public M(a : int, b : int) : void { (lo, hi) = (a, b) }', '') + RUN, ['the fact']),
    ('class-no-plus', BOX % ('public M(a : int) : void { lo += a }', '') + RUN, ['the fact']),
    ('class-no-lam', BOX % ('public M(a : int) : void { def f = () => { lo = a }; f() }', '') + RUN, ['the fact']),
    ('class-no-lam2', BOX % ('Go(f : void -> void) : void { f() } public M(a : int) : void { when (a > 5) { hi = 1000; Go(() => lo = a) } }', '') + RUN, ['the fact']),
    ('class-no-iter', BOX % ('public M(a : int, b : int) : IEnumerable[int] { when (a <= b) { lo = a; yield 1; hi = b } }', '') + RUN, ['the fact']),
    ('class-no-foreach', BOX % ('', 'F(l : List[A], n : int) : void { foreach (x in l) x.lo = n }\n') + RUN, ['the fact']),
    ('class-no-fold', BOX % ('', 'F(l : list[A], n : int) : void { l.Iter(x => x.lo = n) }\n') + RUN, ['the fact']),
    ('class-no-guard', BOX % ('Bad(n : int) : bool { lo = n; true } public M(n : int) : void { match (n) { | 1 when Bad(n) => () | _ => () } }', '') + RUN, ['the fact']),
    ('class-no-guard2', BOX % ('public M(n : int) : void { match (n) { | 1 when ({ lo = n; Look(); true }) => hi = n | _ => () } }', '') + RUN, ['the fact']),
    ('class-no-break', BOX % ('public M(a : int, b : int) : void { when (a <= b) { while (true) { lo = a; when (b == 3) break; hi = b } } }', '') + RUN, ['the fact']),
    ('class-no-finret', BOX % ('public M(a : int) : void { try { return } finally { lo = a } }', '') + RUN, ['the fact']),
    ('class-no-rethrow', BOX % ('public M(a : int, b : int) : void { try { lo = a; throw System.Exception() } catch { | _ => () } }', '') + RUN, ['the fact']),
    ('class-no-lock', BOX % ('public M(a : int) : void { lock (this) { lo = a } }', '') + RUN, ['the fact']),
    ('class-no-using', BOX % ('public M(a : int) : void { using (System.IO.MemoryStream()) { lo = a } }', '') + RUN, ['the fact']),
    ('class-no-async', BOX % ('public async M(a : int) : System.Threading.Tasks.Task { lo = a; await System.Threading.Tasks.Task.Delay(1); hi = 2147483647 }', '') + RUN, ['the fact']),
    ('class-no-generic', 'public class G[T] { mutable n : int; mutable t : T; fact { n >= 0 }\n public M(a : int, x : T) : void { n = a; t = x } }\n' + RUN, ['the fact']),
    ('class-no-generic2', 'public class G[T] { public mutable n : int; fact { n >= 0 } }\nF(g : G[string], a : int) : void { g.n = a }\n' + RUN, ['the fact']),
    ('class-no-virtual', 'public class B { public this() { V() } public virtual V() : void { } }\npublic class A : B { mutable n : int; fact { n > 0 }\n public this() { base(); n = 1 } public override V() : void { System.Console.WriteLine(n) } }\n' + RUN, ['the fact']),
    ('class-no-record', '[Record] public class A { mutable n : int; fact { n > 0 }\n public Get() : int { n } }\n' + RUN, ['the fact']),
    ('class-no-ctor-catch', BOX % ('public this(a : int) { try { hi = 5; lo = 100 / a; hi = 100 } catch { | _ => () } }', '') + RUN, ['the fact']),
    ('class-no-out', BOX % ('static O(x : out int) : void { x = 5 } public M() : void { O(out lo) }', '') + RUN, ['the fact']),
    ('class-no-cond', BOX % ('public M(a : int) : void { hi = if (a > 0) { lo = a; Look(); a } else hi }', '') + RUN, ['the fact']),
    ('class-no-order', BOX % ('Two() : int { Look(); 5 } public M() : void { lo = 5; hi = Two() }', '') + RUN, ['the fact']),
    ('class-no-unchecked', BOX % ('public M() : void { unchecked { hi = hi + 1 } }', '') + RUN, ['the fact']),
    ('class-no-static-other', 'mutable n : int = 1;\nfact { n > 0 }\npublic class K { public static Z(a : int) : void { n = a } }\n' + RUN, ['the fact']),
    ('class-no-static-lam', 'mutable n : int = 1;\nfact { n > 0 }\nZ(a : int) : int -> void { x => n = x + a }\n' + RUN, ['the fact']),
    ('class-no-arrow', BOX % ('public Lo : int { get { lo } set { lo = value } }', '') + RUN, ['the fact']),
    ('class-no-nested', BOX % ('public class In { public M(x : A, n : int) : void { x.lo = n } }', '') + RUN, ['the fact']),
    ('class-no-ternary-this', BOX % ('public M(o : A, n : int) : void { (if (n > 0) this else o).lo = n }', '') + RUN, ['the fact']),
    ('class-no-delegate', BOX % ('public M(n : int) : void { hi = 0; def h = System.Action(() => lo = n); h.Invoke() }', '') + RUN, ['the fact']),
    ('class-no-dispose', 'public class A : System.IDisposable { mutable n : int = 1; fact { n > 0 }\n public Dispose() : void { n = 0 } }\n' + RUN, ['the fact']),
    ('class-meok', BOX % ('public M(a : int) : void { def me = this; when (a <= me.hi) { me.lo = a; hi = a } }', '') + RUN, None),
    ('class-otherok', BOX % ('', 'F(p : A, q : A, n : int) : void { when (n <= p.hi) p.lo = n; when (n >= q.lo) q.hi = n }\n') + RUN, None),
    ('class-swapok', BOX % ('public M() : void { when (lo == hi) lo <-> hi }', '') + RUN, None),
    ('class-tupleok', BOX % ('public M(a : int, b : int) : void { when (a <= b) { (lo, hi) = (a, b) } }', '') + RUN, None),
    ('class-genericok', 'public class G[T] { mutable n : int; mutable t : T; fact { n >= 0 }\n public M(a : int, x : T) : void { when (a > 0) n = a; t = x } }\n' + RUN, None),
    ('class-lockok', BOX % ('public M(a : int) : void { lock (this) { when (a <= hi) lo = a } }', '') + RUN, None),
    ('class-plusok', BOX % ('public M(a : int) : void { when (a > 0 && a <= hi - lo) lo += a }', '') + RUN, None),
    ('class-recordok', 'using System.Collections.Generic;\n' + 'public class A { mutable n : int = 1; items : Dictionary[string, int] = Dictionary(); fact { n > 0 }\n public Get(s : string) : int { items[s] = n; n++; n } }\n' + RUN, None),
    ('class-asyncok', BOX % ('public async M(a : int) : System.Threading.Tasks.Task { await System.Threading.Tasks.Task.Delay(1); when (a <= hi) lo = a }', '') + RUN, None),
    ('class-iterok', BOX % ('public M(a : int, b : int) : IEnumerable[int] { when (a <= b) { lo = a; hi = b; yield 1 } }', '') + RUN, None),
    ('class-no-after-lambda', BOX % ('M() : void { def f = () => Look(); f(); lo = hi; hi = lo - 1 }', '') + RUN, ['the fact']),
    ('class-after-lambda', BOX % ('M() : void { def f = () => Look(); f(); hi = lo; }', '') + RUN, None),
    ('class-no-tostring', BOX % ('override public ToString() : string { lo = 0; hi = 0; "" }\n M() : void { when (hi > 5) { def h = hi; def s = System.String.Format("{0}", this); System.Console.WriteLine(s); lo = h } }', '') + RUN, ['the fact']),
    # claims in an object's own methods, constructors, accessors and lambdas
    ('object-classfact', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public Up() : int { fact { b >= 0 } def m = b; fact { m <= 1000 } m + 1 }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', None),
    ('object-ensures', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public Up(n : int) : int requires n > 0 && n < 100 ensures value > n { n + 1 }\n}\n\nmodule M { Main() : void { WriteLine(A().Up(4)) } }\n', None),
    ('object-old', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public Add(n : int) : void requires n > 0 && n < 100 && b < 900 ensures b == old(b) + n { b = b + n }\n}\n\nmodule M { Main() : void { A().Add(4) } }\n', None),
    ('object-oldreturn', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public Set(n : int) : void ensures b == n || b == old(b) { when (n < 0) return; b = n }\n}\n\nmodule M { Main() : void { A().Set(4) } }\n', None),
    ('object-callens', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Low(n : int) : int ensures value <= 10 { if (n > 10) 10 else n }\n public Use(n : int) : int { def r = Low(n); fact { r <= 10 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().Use(40)) } }\n', None),
    ('object-callold', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Inc() : void requires b < 100 ensures b == old(b) + 1 { b = b + 1 }\n public Use() : void { b = 5; Inc(); Inc(); fact { b == 7 } WriteLine(b) }\n}\n\nmodule M { Main() : void { A().Use() } }\n', None),
    ('object-scopeend', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 3; { fact { m > 0 } m = 4; } m = -1; m }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', None),
    ('object-loopfact', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 0; fact { m >= 0 } mutable i = 0; while (i < n) { when (m < 50) m = m + 1; i = i + 1 } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loopfield', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public F(n : int) : void { mutable i = 0; while (i < n) { when (b < 1000) b = b + 1; fact { b <= 1000 } i = i + 1 } }\n}\n\nmodule M { Main() : void { A().F(9) } }\n', None),
    ('object-getter', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public G : int { get { fact { b >= 0 } b } }\n}\n\nmodule M { Main() : void { WriteLine(A().G) } }\n', None),
    ('object-setter', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public G : int { get { b } set { when (value > 0) { b = value; fact { b > 0 } } } }\n}\n\nmodule M { Main() : void { A().G = 5 } }\n', None),
    ('object-ctor', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public this(n : int) { b = if (n < 0) 0 else n; fact { b >= 0 } }\n}\n\nmodule M { Main() : void { WriteLine(A(4).b) } }\n', None),
    ('object-autoprop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { public L : int { get; set; }\n public F() : void { L = 5; fact { L == 5 } WriteLine(L) } }\nmodule M { Main() : void { A().F() } }\n', None),
    ('object-property', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { property { x >= 0 || x < 0 } x }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', None),
    ('object-assume', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { Clear(); assume { b < 5 } b }\n Clear() : void { b = 0; WriteLine("c") }\n}\n\nmodule M { Main() : void { WriteLine(A().F(1)) } }\n', ['cannot prove the assumption `b < 5\'', 'no caller can be asked']),
    ('object-assumeuse', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : int { Clear(); assume { b < 5 } fact { b < 9 } b }\n Clear() : void { b = 0; WriteLine("c") }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['cannot prove the assumption `b < 5\'', 'no caller can be asked']),
    ('object-lambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { def f = (y : int) => { if (y > 3) { fact { y > 2 } y } else 0 }; f(x) }\n}\n\nmodule M { Main() : void { WriteLine(A().F(4)) } }\n', None),
    ('object-staticlambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public static F(x : int) : int { def f = (y : int) => { if (y > 3) { fact { y > 2 } y } else 0 }; f(x) }\n}\n\nmodule M { Main() : void { WriteLine(A.F(4)) } }\n', None),
    ('object-inherited', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { protected mutable b : int; fact { b >= 0 } public Set(n : int) : void { when (n > 0) b = n } }\npublic class B : A { public Get() : int { fact { b >= 0 } b } }\nmodule M { Main() : void { WriteLine(B().Get()) } }\n', None),
    ('object-struct', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic struct P { public x : int; public this(n : int) { x = n } public F() : int { if (x > 3) { fact { x > 2 } x } else 0 } }\nmodule M { Main() : void { WriteLine(P(5).F()) } }\n', None),
    ('object-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public F(o : A) : int { if (o == null) 0 else { fact { o.b >= 0 } o.b } }\n}\n\nmodule M { Main() : void { WriteLine(A().F(A())) } }\n', None),
    ('object-nullref', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public s : string; public F() : int { if (s != null) { fact { s != null } s.Length } else 0 }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', None),
    ('object-twofacts', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 1; mutable k = 2; fact { m > 0 } fact { k > m } k = 10; m = 5; m + k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(1)) } }\n', None),
    ('object-andfact', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 1; mutable k = 2; fact { m > 0 && (k > m || n > 3) } when (n > 1) k = 10; m = 1; m + k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(1)) } }\n', None),
    ('object-match', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 0; fact { m < 9 } match (n) { | 1 => m = 3 | 2 => m = 8 | _ => () } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F(2)) } }\n', None),
    ('object-tryok', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 1; fact { m > 0 } try { m = 4; WriteLine(n) } catch { | _ is System.Exception => m = 2 } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F(2)) } }\n', None),
    ('object-unrelatedlambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 1; fact { m > 0 } def f = () => { WriteLine(m); 3 }; def g : void -> int = f; m = 2; g() + m }\n}\n\nmodule M { Main() : void { WriteLine(A().F(2)) } }\n', None),
    ('object-generic', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class G[T] { mutable n : int; fact { n >= 0 } public Add(t : T) : void { when (n < 9) n++; fact { n >= 0 } WriteLine(t) } }\nmodule M { Main() : void { G.[string]().Add("x") } }\n', None),
    ('object-float', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : double) : double { if (x > 1.0) { fact { x > 0.5 } x } else 0.0 }\n}\n\nmodule M { Main() : void { WriteLine(A().F(2.0)) } }\n', None),
    ('object-ownstaticens', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n static Cap(n : int) : int ensures value <= 5 { if (n > 5) 5 else n }\n public F(n : int) : int { def r = Cap(n); fact { r <= 5 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().F(7)) } }\n', None),
    ('object-no-tostring', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public override ToString() : string { b = 9; "a" }\n public F() : void { b = 3; def s = System.String.Format("{0}", this); fact { b == 3 } WriteLine(s) }\n}\n\nmodule M { Main() : void { A().F() } }\n', ['the fact']),
    ('object-no-writer', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class W : System.IO.StringWriter { public a : A; public this(a : A) { this.a = a } public override WriteLine(s : string) : void { a.b = 9 } }\npublic class A { public mutable b : int; public F() : void { b = 3; fact { b == 3 } WriteLine("x") } }\nmodule M { Main() : void { { def a = A(); SetOut(W(a)); a.F() } } }\n', ['the fact']),
    ('object-no-tostringclass', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { mutable lo : int; mutable hi : int; fact { lo <= hi }\n public override ToString() : string { lo = 0; hi = 0; "a" }\n public F() : void { lo = 1; hi = 9; def h = hi; def s = System.String.Format("{0}", this); lo = h; } }\nmodule M { Main() : void { A().F() } }\n', ['the fact']),
    ('object-no-simple', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { fact { n > 5 } n }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-getter', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public static G : int { get { mutable n = 3; n = 4; fact { n > 5 } n } }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-getter2', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public G : int { get { fact { b > 5 } b } }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-ctor', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public this(n : int) { fact { n > 5 } b = n }\n}\n\nmodule M { Main() : void { WriteLine(A(1).b) } }\n', ['the fact']),
    ('object-no-lambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { def f = (y : int) => { fact { y > 2 } y }; f(x) }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-staticlambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public static F(x : int) : int { def f = (y : int) => { fact { y > 2 } y }; f(x) }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-ensures', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public Up(n : int) : int ensures value > n { fact { true } if (n > 7) n else 100 }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['ensures']),
    ('object-no-oldbad', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public Up(n : int) : void requires n > 0 && n < 9 ensures b == old(b) + n { fact { true } b = n }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['ensures']),
    ('object-no-broken', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 3; fact { m > 0 } when (n > 3) { m = -1; m = 5 } m }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-loopbreak', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable m = 3; fact { m > 0 } mutable i = 0; while (i < n) { m = m - 1; i = i + 1 } m }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-callbreaks', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : void { b = 3; fact { b > 0 } G() }\n G() : void { b = 0 }\n}\n\nmodule M { Main() : void { A().F() } }\n', ['the fact']),
    ('object-no-escaping', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public f : void -> int; public mutable g : void -> int;\n public F() : void { mutable m = 1; { fact { m > 0 } g = () => { fact { m > 0 } m }; } m = -1; WriteLine(g()) }\n}\n\nmodule M { Main() : void { A().F() } }\n', ['the fact']),
    ('object-no-outerlambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : int { mutable m = 1; def f = () => { m = -1 }; { fact { m > 0 } f(); } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['the fact']),
    ('object-no-innerlambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : int { mutable m = 1; { fact { m > 0 } def f = () => { m = -1 }; f(); } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['the fact']),
    ('object-no-virtual', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { public virtual U(n : int) : int ensures value > n { if (n < 100) n + 1 else throw System.Exception() }\n public F() : int { def r = U(4); fact { r > 4 } r } }\npublic class B : A { public override U(n : int) : int { n - 3 } }\nmodule M { Main() : void { WriteLine(B().F()) } }\n', ['the fact']),
    ('object-no-callother', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Inc() : void requires b < 100 ensures b == old(b) + 1 { b = b + 1 }\n public Use(o : A) : void { b = 5; o.Inc(); fact { b == 5 } }\n}\n\nmodule M { Main() : void { { def a = A(); a.Use(a) } } }\n', ['the fact']),
    ('object-no-otherwrite', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(o : A) : void { b = 5; fact { b == 5 } o.b = 1 }\n}\n\nmodule M { Main() : void { { def a = A(); a.F(a) } } }\n', ['the fact']),
    ('object-no-byref', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n static R(x : ref int) : void { x = -4 }\n public F() : int { mutable m = 1; fact { m > 0 } R(ref m); m }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['the fact']),
    ('object-no-byrefcatch', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n static R(x : ref int) : void { x = -4; throw System.Exception() }\n public F() : int { mutable m = 1; try { fact { m > 0 } R(ref m); } catch { | _ is System.Exception => fact { m > 0 } } m }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['the fact']),
    ('object-no-assumefalse', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { assume { x < 5 } x }\n}\n\nmodule M { Main() : void { WriteLine(A().F(7)) } }\n', ['this call breaks `x < 5\'']),
    ('object-no-overflow', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { fact { x + 1 > x } x }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-afterthrow', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { try { b = 1; WriteLine(x); b = 2; } catch { | _ is System.Exception => () } fact { b == 2 } b }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-struct', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic struct P { public mutable x : int; public F() : void { x = 5; Z(); fact { x == 5 } } Z() : void { x = 1 } }\nmodule M { Main() : void { { mutable p = P(); p.F() } } }\n', ['the fact']),
    ('object-no-otherwise', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Low(n : int) : int ensures value <= 10 otherwise WriteLine("no") { n }\n public Use(n : int) : int { def r = Low(n); fact { r <= 10 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().Use(40)) } }\n', ['the fact']),
    ('object-no-mutparam', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Low(mutable n : int) : int ensures value == n { n = 3; n }\n public Use() : int { def r = Low(9); fact { r == 9 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().Use()) } }\n', ['the fact']),
    ('object-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : void { fact { Z() > 1 } }\n Z() : int { 4 }\n}\n\nmodule M { Main() : void { A().F(); WriteLine(1) } }\n', None),
    ('object-no-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : void { fact { Z() > 1 } }\n Z() : int { b }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-static', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public static mutable k : int = 4; public F() : void { fact { k > 1 } }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    # what is known in a loop and after it
    ('object-loop-exit', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; while (i < n) i = i + 1; fact { i >= n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', None),
    ('object-loop-equal', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 ensures value == n { mutable i = 0; while (i < n) i = i + 1; fact { i == n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', None),
    ('object-loop-step', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 && n < 1000 { mutable i = 0; mutable k = 5; while (i < n) { i = i + 1; k = k + 1 } fact { k == n + 5 } k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', None),
    ('object-loop-down', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 { mutable i = n; while (i > 0) i = i - 1; fact { i == 0 } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', None),
    ('object-loop-notequal', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 { mutable i = 0; while (i != n) i = i + 1; fact { i == n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', None),
    ('object-loop-break', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; mutable r = 0; while (i < n) { i = i + 1; when (i == 7) { r = 1; break } } fact { r == 0 || i == 7 } fact { i >= 0 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-return', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int ensures value >= 0 { fact { true } mutable i = 0; while (i < n) { when (i == 7) return i; i = i + 1 } 0 }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-continue', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; while (i < n) { i = i + 1; when (i == 3) continue; fact { i != 3 } } fact { i >= n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-for', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 { mutable s = 0; for (mutable i = 0; i < n; i++) { fact { i < n && i >= 0 } when (s < 9) s++ } fact { s >= 0 } s }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-other-promise', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\npublic class A {\n public mutable b : int; fact { b >= 0 && b <= 1000 }\n public Get() : int ensures value == b && value >= old(b) { b }\n public F(o : A) : int { if (o == null) 0 else { def r = o.Get(); fact { r == o.b && r >= 0 } r } }\n}\nmodule M { Main() : void { System.Console.WriteLine(A().F(A())) } }\n', None),
    ('object-loop-nested', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 && n < 100 { mutable i = 0; while (i < n) { mutable j = 0; while (j < i) { fact { j < n } j = j + 1 } property { j == i } i = i + 1 } fact { i == n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-field', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : void requires n >= 0 && n < 1000 ensures b == n { b = 0; while (b < n) b = b + 1; fact { b == n } }\n}\n\nmodule M { Main() : void { A().F(9) } }\n', None),
    ('object-loop-fieldstep', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : void requires n >= 0 && n < 100 && b < 1000 && b > 0 ensures b == old(b) + n { fact { true } mutable i = 0; while (i < n) { b = b + 1; i = i + 1 } }\n}\n\nmodule M { Main() : void { { def a = A(); a.b = 4; a.F(9) } } }\n', None),
    ('object-loop-outside', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { b = 4; mutable i = 0; while (i < n) i = i + 1; fact { b == 4 } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-arr', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(a : array[int]) : int requires a != null { mutable i = 0; mutable s = 0; while (i < a.Length) { { fact { i >= 0 && i < a.Length } s = a[i] } i = i + 1 } s }\n}\n\nmodule M { Main() : void { WriteLine(A().F(array[1,2])) } }\n', None),
    ('object-loop-tailfn', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 ensures value == n { fact { true } def go(i, k) { if (k <= 0) i else go(i + 1, k - 1) } go(0, n) }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-innertail', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { def go(i) { if (i >= 9) i else go(i + 1) } def r = go(0); fact { r >= 9 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-loop-classloop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public G(n : int) : void { mutable i = 0; b = 0; while (i < n && i < 1000) { b = b + 1; i = i + 1 } }\n}\n\nmodule M { Main() : void { A().G(5) } }\n', None),
    ('object-loop-dirtyloop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { public mutable lo : int; public mutable hi : int; fact { lo <= hi } public G(n : int) : void { mutable i = 0; lo = 7; while (i < 9) i = i + 1; hi = i } }\nmodule M { Main() : void { A().G(5) } }\n', None),
    ('object-loop-writeln', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { b = 3; mutable i = 0; while (i < 5) { WriteLine(i); i = i + 1 } fact { b == 3 && i == 5 } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', None),
    ('object-no-loop-exit', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; while (i < n) i = i + 1; fact { i == n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(-5)) } }\n', ['the fact']),
    ('object-no-loop-over', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n > 0 { mutable i = 0; while (i < n) i = i + 2; fact { i == n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', ['the fact']),
    ('object-no-loop-break', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; while (i < n) { i = i + 1; when (i == 7) break } fact { i >= n } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    ('object-no-loop-return', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int ensures value == 0 { fact { true } mutable i = 0; while (i < n) { when (i == 7) return i; i = i + 1 } 0 }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['ensures']),
    ('object-no-loop-step', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int requires n >= 0 && n < 1000 { mutable i = 0; mutable k = 5; while (i < n) { i = i + 1; when (i != 3) k = k + 1 } fact { k == n + 5 } k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', ['the fact']),
    ('object-no-loop-field', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : void { b = 4; mutable i = 0; while (i < n) { i = i + 1; Z() } fact { b == 4 } }\n Z() : void { b = 1 }\n}\n\nmodule M { Main() : void { A().F(5) } }\n', ['the fact']),
    ('object-no-loop-field2', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : void { b = 4; mutable i = 0; while (i < n) { i = i + 1; b = i } fact { b == 4 } }\n}\n\nmodule M { Main() : void { A().F(5) } }\n', ['the fact']),
    ('object-no-loop-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(o : A) : void { b = 4; mutable i = 0; while (i < 3) { i = i + 1; o.b = i } fact { b == 4 } }\n}\n\nmodule M { Main() : void { { def a = A(); a.F(a) } } }\n', ['the fact']),
    ('object-no-loop-first', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; mutable k = 0; while (i < n) { fact { k == 0 } k = 1; i = i + 1 } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', ['the fact']),
    ('object-no-loop-second', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable k = 0; mutable i = 0; while (i < n) { i = i + 1; when (i == 2) k = 7 } fact { k == 0 } i }\n}\n\nmodule M { Main() : void { WriteLine(A().F(5)) } }\n', ['the fact']),
    ('object-no-loop-params', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { def go(i, k) { if (k <= 0) i else go(i + 2, k - 1) } def r = go(0, n); fact { r == n || n < 0 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    ('object-no-loop-nontail', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable s = 0; def go(k) { when (k > 0) { go(k - 1); s = s + 1 } } go(n); fact { s == 0 } s }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    ('object-no-loop-twocalls', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : int { mutable s = 0; def go(k) { when (k > 0) { s = s + 1; go(k - 1) } } go(1); go(1); fact { s <= 1 } s }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', ['the fact']),
    ('object-no-loop-class', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n fact { b >= 0 && b <= 1000 }\n public G(n : int) : void { mutable i = 0; while (i < n) { b = b + 1; i = i + 1 } }\n}\n\nmodule M { Main() : void { A().G(5000) } }\n', ['the fact']),
    ('object-no-loop-classdirty', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { public mutable lo : int; public mutable hi : int; fact { lo <= hi } public G(n : int) : void { mutable i = 0; lo = 7; while (i < n) i = i + 1; hi = i } }\nmodule M { Main() : void { A().G(5) } }\n', ['the fact']),
    ('object-no-loop-classstop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A { public mutable lo : int; public mutable hi : int; fact { lo <= hi } public G(a : array[int]) : void { mutable i = 0; lo = 7; while (i < 9) { i = i + a[i] } hi = 100 } }\nmodule M { Main() : void { A().G(array[1]) } }\n', ['the fact']),
    ('object-no-loop-nestedbad', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; mutable t = 0; while (i < n) { mutable j = 0; while (j < i) { j = j + 1; t = t + 1 } i = i + 1 } fact { t <= i } t }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    ('object-no-loop-lambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable k = 1; def f = () => { k = k + 5 }; mutable i = 0; while (i < n) { f(); i = i + 1 } fact { k == 1 } k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    ('object-no-loop-tryloop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(n : int) : int { mutable i = 0; mutable k = 0; try { while (i < n) { i = i + 1; k = 100 / (3 - i) } } catch { | _ is System.Exception => () } fact { k == 0 || i >= n } k }\n}\n\nmodule M { Main() : void { WriteLine(A().F(9)) } }\n', ['the fact']),
    # properties of functions whose code is statements
    ('object-property-clamp', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) <= 10 }\nSystem.Console.WriteLine(Clamp(40));\n', None),
    ('object-property-two', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) <= x }\nproperty { Clamp(x) == 10 || Clamp(x) == x }\nSystem.Console.WriteLine(Clamp(40));\n', None),
    ('object-property-concrete', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(40) == 10 }\nSystem.Console.WriteLine(Clamp(40));\n', None),
    ('object-property-nested', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nTwice(x : int) : int { def a = Clamp(x); def b = Clamp(a); a + b }\nproperty { Twice(x) <= 20 }\nSystem.Console.WriteLine(Twice(40));\n', None),
    ('object-property-loop', 'using Nemerle.Imperative;\nCount(n : int) : int { mutable i = 0; while (i < n) i = i + 1; i }\nproperty { Count(n) >= n }\nproperty { Count(n) >= 0 }\nSystem.Console.WriteLine(Count(4));\n', None),
    ('object-property-recursive', 'Sum(n : int) : int { mutable r = 0; when (n > 0) { def k = Sum(n - 1); r = n + k } r }\nproperty { Sum(x) >= 0 }\nSystem.Console.WriteLine(Sum(4));\n', None),
    ('object-property-rec2', 'Up(n : int, k : int) : int { mutable r = k; when (n > 0) { def t = Up(n - 1, k); r = t + 1 } r }\nproperty { Up(n, k) >= k }\nSystem.Console.WriteLine(Up(4, 2));\n', None),
    ('object-property-lemma', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) <= 10 }\nUse(n : int) : int { def c = Clamp(n); c }\nproperty { Use(n) < 11 }\nSystem.Console.WriteLine(Use(99));\n', None),
    ('object-property-throws', 'Pos(n : int) : int { mutable r = n; when (n < 0) throw System.Exception(); r }\nproperty { Pos(x) >= 0 }\nSystem.Console.WriteLine(Pos(4));\n', None),
    ('object-property-inmethod', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nF(n : int) : int { property { Clamp(y) <= 10 } n }\nSystem.Console.WriteLine(F(4));\n', None),
    ('object-property-onestep', 'Sq(n : int) : int { if (n <= 0) 0 else n + Sq(n - 1) }\nproperty { Sq(x) >= 0 }\nproperty { Sq(10) == 55 }\nSystem.Console.WriteLine(Sq(4));\n', None),
    ('object-property-bool', 'Odd(n : int) : bool { mutable r = false; when (n % 2 != 0) r = true; r }\nproperty { !Odd(4) }\nSystem.Console.WriteLine(Odd(4));\n', None),
    ('object-no-property-clamp', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) <= 9 }\nSystem.Console.WriteLine(Clamp(40));\n', ['the property']),
    ('object-no-property-neg', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) >= 0 }\nSystem.Console.WriteLine(Clamp(40));\n', ['the property']),
    ('object-no-property-concrete', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(40) == 11 }\nSystem.Console.WriteLine(Clamp(40));\n', ['the property']),
    ('object-no-property-loop', 'using Nemerle.Imperative;\nCount(n : int) : int { mutable i = 0; while (i < n) i = i + 1; i }\nproperty { Count(n) == n }\nSystem.Console.WriteLine(Count(4));\n', ['the property']),
    ('object-no-property-recursive', 'Sum(n : int) : int { mutable r = 0; when (n > 0) { def k = Sum(n - 1); r = n + k } r }\nproperty { Sum(x) >= x + 1 }\nSystem.Console.WriteLine(Sum(4));\n', ['the property']),
    ('object-no-property-recbase', 'Sum(n : int) : int { mutable r = -5; when (n > 0) { def k = Sum(n - 1); r = n + k } r }\nproperty { Sum(x) >= 0 }\nSystem.Console.WriteLine(Sum(4));\n', ['the property']),
    ('object-no-property-recswap', 'Up(n : int, k : int) : int { mutable r = k; when (n > 0) { def t = Up(n - 1, k - 3); r = t + 1 } r }\nproperty { Up(n, k) >= k }\nSystem.Console.WriteLine(Up(4, 2));\n', ['the property']),
    ('object-no-property-state', 'mutable s : int = 0;\nNext() : int { s = s + 1; def r = s; r }\nproperty { Next() == Next() }\nSystem.Console.WriteLine(Next());\n', ['the property']),
    ('object-no-property-state2', 'mutable s : int = 0;\nNext() : int { s = s + 1; def r = s; r }\nproperty { Next() == 1 }\nSystem.Console.WriteLine(Next());\n', ['the property']),
    ('object-no-property-assume', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nassume { Clamp(x) <= 9 }\nSystem.Console.WriteLine(Clamp(40));\n', ['the assumption']),
    ('object-no-property-random', 'Rnd() : int { def r = System.Random().Next(); r }\nproperty { Rnd() == Rnd() }\nSystem.Console.WriteLine(Rnd());\n', ['the property']),
    ('object-no-property-overflow', 'Clamp(x : int) : int { mutable r = 0; if (x > 10) r = 10 else r = x; r }\nproperty { Clamp(x) - 1 < Clamp(x) }\nSystem.Console.WriteLine(Clamp(40));\n', ['the property']),
    ('object-no-property-endless-up', 'Up(n : int) : int { mutable r = 0; r = Up(n + 1); r }\nproperty { Up(x) == 5 }\nSystem.Console.WriteLine(1);\n', ['main.n:2:', 'cannot prove the property']),
    ('object-no-property-endless-same', 'Same(n : int) : int { mutable r = 0; r = Same(n); r }\nproperty { Same(x) == 5 }\nSystem.Console.WriteLine(1);\n', ['main.n:2:', 'cannot prove the property']),
    ('object-no-property-endless-down', 'Down(n : int) : int { mutable r = 0; r = Down(n - 1); r }\nproperty { Down(x) == 5 }\nSystem.Console.WriteLine(1);\n', ['main.n:2:', 'cannot prove the property']),
    ('object-no-property-always-throws', 'Never(n : int) : int { mutable r = n; r = 2; throw System.Exception(); }\nproperty { Never(x) == 5 }\nSystem.Console.WriteLine(1);\n', ['main.n:2:', 'can never be evaluated']),
    ('object-no-property-endless-loop', 'using Nemerle.Imperative;\nSpin(n : int) : int { mutable r = n; while (true) r = 1; r }\nproperty { Spin(x) == 5 }\nSystem.Console.WriteLine(1);\n', ['main.n:3:', 'can never be evaluated']),
    # what runs after a loop, and loops run by other loops and closures
    ('object-loop-then-call', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; while (i < 5) i = i + 1; fact { i == 5 } System.Console.Write(""); i }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-loop-then-list', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; while (i < 5) i = i + 1; fact { i == 5 } def l = [i]; l.Length }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-loop-then-two', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; while (i < 5) i = i + 1; System.Console.Write(""); System.Console.Write(""); property { i == 5 } i }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-loop-then-object', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; while (i < 5) i = i + 1; fact { i == 5 } def s = System.Text.StringBuilder(); _ = s.Append(i); s.Length }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-loop-then-inloop', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; mutable k = 0; while (i < 5) { i = i + 1; System.Console.Write("");  k = k + 1 } property { k == i } i }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-loop-then-closureother', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; while (i < 5) i = i + 1; fact { i == 5 } mutable z = 0; def g() { z = z + 1 } Run(g); z + i }\n}\nSystem.Console.WriteLine(A().F(3));\n', None),
    ('object-no-loop-then-closure', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; def g() { i = i + 1 } while (i < 5) i = i + 1; fact { i == 5 } Run(g); i }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-no-loop-then-closureloop', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; def lp() { when (i < 7) { i = i + 1; lp() } } def g() { lp() } i = 5; fact { i == 5 } Run(g); i }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-no-loop-then-closureloop2', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable i = 0; def l2() { when (i < 7) { i = i + 1; l2() } } def l1(k) { if (k > 0) l1(k - 1) else l2() } def g() { l1(2) } i = 5; property { i == 5 } Run(g); property { i == 5 } i }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-no-loop-then-outerloop', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable x = 0; def l2(k) { when (k > 0) { x = x + 1; l2(k - 1) } } mutable j = 0; while (j < 3) { l2(2); j = j + 1 } property { x == 0 } x }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-no-loop-then-outerloop2', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { mutable x = 0; mutable j = 0; def l2(k) { when (k > 0) { x = x + 1; l2(k - 1) } } while (j < 3) { property { x == 0 } l2(2); j = j + 1 } x }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-no-loop-then-field', 'using Nemerle.Imperative;\npublic class A {\n public mutable b : int;\n static Run(g : void -> void) : void { g() }\n public F(n : int) : int { b = 0; mutable i = 0; while (i < 5) { b = b + 1; i = i + 1 } System.Console.Write(""); property { b == 0 } i }\n}\nSystem.Console.WriteLine(A().F(3));\n', ['main.n:5:']),
    ('object-loop-twice', 'F(k : int) : int { mutable n = 0; for (mutable i = 0; i < 3; i++) n += 2; property { n >= 0 } property { n == 6 } n + k }\nSystem.Console.WriteLine(F(1));\n', None),
    ('object-static-sum', 'F(k : int) : int { mutable n = k; n = n + 2; property { n >= k } n }\nSystem.Console.WriteLine(F(1));\n', None),
    ('object-no-static-sum', 'F(k : int) : int { mutable n = k; n = n + 2; property { n > k + 2 } n }\nSystem.Console.WriteLine(F(1));\n', ['main.n:1:', 'n > k + 2']),
    ('object-no-loop-twice', 'F(k : int) : int { mutable n = 0; for (mutable i = 0; i < 3; i++) n += 2; property { n == 3 } n + k }\nSystem.Console.WriteLine(F(1));\n', ['main.n:1:', 'n == 3']),
    ('object-message-stays', 'F(x : int) : int requires x > 0 { x }\nClamp(x : int) : int { mutable r = x; when (r > 10) r = 10; r }\nproperty { Clamp(x) <= 10 }\ndef text = try { _ = F(int.Parse("-1")); "no" } catch { | e is System.Exception => e.ToString() };\nSystem.Console.WriteLine(if (text.Contains("x > 0") && !text.Contains("ContractProof")) "ran" else text);\n', None),
    ('object-tuple-arguments', 'Pair(p : int * int) : int { def (a, b) = p; if (a > b) a else b }\nLoop(n : int) : int { def f(a) { def (x, y) = a; if (x > 0) f(x - 1, y) else y } f(n, 7) }\nproperty { Pair(x, y) >= x }\nTwo() : int { def r = Loop(5); r }\nSystem.Console.WriteLine(if (Pair(2, 3) + Two() == 10) "ran" else "no");\n', None),
    ('object-types-stay', 'public class E { public N : int; public this(n : int) { N = n } }\nThree(e : E) : object { mutable x = null; def p = (e, x); x = e; p }\nClamp(x : int) : int { mutable r = x; when (r > 10) r = 10; r }\nproperty { Clamp(x) <= 10 }\ndef name = Three(E(1)).GetType().ToString();\nSystem.Console.WriteLine(if (name.EndsWith("+E]") && !name.Contains("Object")) "ran" else name);\n', None),
    ('object-class-types-stay', 'public class E { public N : int; public this(n : int) { N = n } }\nThree(e : E) : object { mutable x = null; def p = (e, x); x = e; p }\nClamp(x : int) : int { mutable r = x; when (r > 10) r = 10; r }\npublic class Q { mutable b : int; fact { b >= 0 } public Up() : void { when (b < 9) b = b + 1 } }\ndef name = Three(E(1)).GetType().ToString();\nSystem.Console.WriteLine(if (name.EndsWith("+E]") && !name.Contains("Object")) "ran" else name);\n', None),
    ('object-no-other-constructor', 'public class A { a : int; public this(x : int) { a = x } public this() { this(5); property { a == 0 } } public V : int { get { a } } }\nSystem.Console.WriteLine(A().V);\n', ['main.n:1:', 'a == 0']),
    ('object-other-constructor', 'public class A { a : int; public this(x : int) { a = x } public this() { this(5); property { a == 5 || a != 5 } } public V : int { get { a } } }\nSystem.Console.WriteLine(A().V);\n', None),
    ('object-no-property-no-run-returns', 'F(x : int) : int { mutable r = 1; if (x > 5) { when (x >= 3) throw System.Exception() } else throw System.Exception(); r }\nproperty { F(x) == 7 }\nSystem.Console.WriteLine(1);\n', ['main.n:2:', 'can never be evaluated']),
    ('object-no-property-other-input', 'F(x : int, y : int) : int { mutable r = x; when (y != 5) throw System.Exception(); r }\nproperty { F(x, y) <= 5 }\nSystem.Console.WriteLine(F(1, 5));\n', ['main.n:2:', 'y = 5']),
    # what the code of a call says, only where the call is made
    ('object-fact-calls-bool', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Good(x : int) : bool { x >= 0 }\npublic Work(n : int) : void { when (n > 3) { fact { Good(n) } } } }\nM.Work(7);\n', None),
    ('object-fact-calls-method', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Sum() : int { if (a > 100 || b > 100 || a < 0 || b < 0) 0 else a + b }\npublic Work(o : C, xs : array[int]) : void { a = 2; b = 3; fact { Sum() == 5 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-fact-method-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; public IsZero() : bool { a == 0 }\npublic Work(o : C, xs : array[int]) : void { when (o != null) { o.a = 0; fact { o.IsZero() } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-result-stmts', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Count(x : int) : int { mutable r = 1; when (x > 3) r = 2; r }\npublic Work(n : int) : void { def r = Count(n); fact { r == 1 || r == 2 } } }\nM.Work(7);\n', None),
    ('object-result-method', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Pick() : int { if (a > 0) 1 else 2 }\npublic Work(o : C, xs : array[int]) : void { def r = Pick(); fact { r > 0 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-result-writes', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Set() : int { a = 4; 9 }\npublic Work(o : C, xs : array[int]) : void { def r = Set(); fact { r == 9 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-no-method-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Sum() : int { a }\npublic Work(o : C, xs : array[int]) : void { a = 2; fact { Sum() == 3 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:5:']),
    ('object-no-virtual-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass D : C { public override Hook() : int { 2 } }\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; public virtual Hook() : int { 1 }\npublic Work(o : C, xs : array[int]) : void { fact { o == null || o.Hook() == 1 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:6:']),
    ('object-no-writes-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Bump() : int { a = a + 1; a }\npublic Work(o : C, xs : array[int]) : void { fact { Bump() == Bump() } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:5:']),
    ('object-no-result-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Clamp(x : int) : int { if (x < 0) 0 else x }\npublic Work(n : int) : void { def r = Clamp(n); fact { r <= 9 } } }\nM.Work(7);\n', ['main.n:5:']),
    ('object-no-throws-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { T(x : int) : bool { if (x > 3) throw System.Exception() else true }\npublic Work(n : int) : void { fact { T(n) } } }\nM.Work(7);\n', ['main.n:5:']),
    ('object-property-guarded', 'using Nemerle.Imperative;\nT(x : int) : bool { mutable r = true; when (x == 123457) throw System.Exception(); r }\nproperty { x == 123457 || T(x) }\nSystem.Console.WriteLine(1);\n', None),
    ('object-no-property-and', 'using Nemerle.Imperative;\nT(x : int) : bool { mutable r = true; when (x == 123457) throw System.Exception(); r }\nproperty { x != 123457 && T(x) }\nSystem.Console.WriteLine(1);\n', ['main.n:3:', 'x = 123457']),
    ('object-no-property-or', 'using Nemerle.Imperative;\nT(x : int) : bool { mutable r = true; when (x == 123457) throw System.Exception(); r }\nproperty { x > 123457 || x < 123457 && T(x) }\nSystem.Console.WriteLine(1);\n', ['main.n:3:', 'x = 123457']),
    ('object-no-property-if', 'using Nemerle.Imperative;\nT(x : int) : bool { mutable r = true; when (x == 123457) throw System.Exception(); r }\nproperty { if (x != 123457) T(x) else false }\nSystem.Console.WriteLine(1);\n', ['main.n:3:', 'x = 123457']),
    ('object-no-property-otherwise', 'using Nemerle.Assertions;\nLow(n : int) : int ensures value <= 123456 otherwise System.Console.WriteLine("no") { mutable r = n; r }\nproperty { Low(x) <= 123456 }\nSystem.Console.WriteLine(1);\n', ['main.n:3:', '123457']),
    # objects of other classes, arrays, `match' and text
    ('object-fact-calls', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Twice(x : int) : int { if (x > 1000) 0 else x * 2 }\npublic Work(n : int) : void { fact { Twice(3) == 6 } } }\nM.Work(7);\n', None),
    ('object-fact-calls-arg', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Clamp(x : int) : int { if (x < 0) 0 else if (x > 9) 9 else x }\npublic Work(n : int) : void { fact { Clamp(n) >= 0 && Clamp(n) <= 9 } } }\nM.Work(7);\n', None),
    ('object-result-plain', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Clamp(x : int) : int { if (x < 0) 0 else if (x > 9) 9 else x }\npublic Work(n : int) : void { def r = Clamp(n); fact { r >= 0 && r <= 9 } } }\nM.Work(7);\n', None),
    ('object-result-same', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Twice(x : int) : int { if (x > 1000 || x < 0) 0 else x * 2 }\npublic Work(n : int) : void { def r = Twice(n); fact { r == Twice(n) } } }\nM.Work(7);\n', None),
    ('object-other-object', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (o != null) { o.a = 4; fact { o.a == 4 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-two-fields-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (o != null) { o.a = 4; o.b = 5; fact { o.a + o.b == 9 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-other-class', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; }\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { def q = Q(); q.v = 4; fact { q.v == 4 } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-through-field', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (next != null) { next.a = 4; fact { next.a == 4 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-element', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (xs != null && xs.Length > 2) { xs[1] = 5; fact { xs[1] == 5 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-element-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (xs != null && xs.Length > 2) { xs[1] = 5; xs[2] = 6; fact { xs[1] == 5 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', None),
    ('object-match-in-fact', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { \npublic Work(n : int) : void { fact { match (n) { | 3 => true | x => x != 3 } } } }\nM.Work(7);\n', None),
    ('object-text-equal', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { \npublic Work(n : int) : void { def s = "ab"; fact { s == "ab" } } }\nM.Work(7);\n', None),
    ('object-text-length', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { \npublic Work(n : int) : void { def s = "ab"; fact { s.Length == 2 } } }\nM.Work(7);\n', None),
    ('object-text-param', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Is(s : string) : bool { s == "ab" }\npublic Work(n : int) : void { fact { Is("ab") } } }\nM.Work(7);\n', None),
    ('object-no-fact-calls-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Twice(x : int) : int { if (x > 1000) 0 else x * 2 }\npublic Work(n : int) : void { fact { Twice(n) == 6 } } }\nM.Work(7);\n', ['main.n:']),
    ('object-no-wraps-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Twice(x : int) : int { unchecked(x * 2) }\npublic Work(n : int) : void { fact { n < 1 || Twice(n) > n } } }\nM.Work(7);\n', ['main.n:']),
    ('object-no-alias-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (o != null) { o.a = 4; a = 5; fact { o.a == 4 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:']),
    ('object-no-element-alias-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; \npublic Work(o : C, xs : array[int]) : void { when (xs != null && xs.Length > 2) { def ys = xs; xs[1] = 5; ys[1] = 6; fact { xs[1] == 5 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:']),
    ('object-no-element-index-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; F(i : int, x : array[int]) : void { when (x != null && i >= 0 && i < x.Length && x.Length > 1) { x[1] = 5; x[i] = 6; fact { x[1] == 5 } } }\npublic Work(o : C, xs : array[int]) : void { F(1, xs) } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:']),
    ('object-no-through-field-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass C { public mutable a : int; public mutable b : int; public mutable next : C; Drop() : void { next = C() }\npublic Work(o : C, xs : array[int]) : void { when (next != null) { next.a = 4; Drop(); fact { next.a == 4 } } } }\ndef c = C(); c.next = C(); c.Work(C(), array[1, 2, 3]);\n', ['main.n:']),
    ('object-no-endless-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Loop(x : int) : int { Loop(x) }\npublic Work(n : int) : void { fact { Loop(n) == 1 } } }\nM.Work(7);\n', ['main.n:']),
    ('object-no-text-value', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { Is(s : string) : bool { s == "ab" }\npublic Work(n : int) : void { fact { Is(n.ToString()) } } }\nM.Work(7);\n', ['main.n:']),
    ('object-heap-two-objects', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); def q = Q(); p.v = 1; q.w = 2; fact { p.v == 1 && q.w == 2 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-chain', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.n = Q(); p.n.v = 4; fact { p.n.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-alias-same', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); def q = p; q.v = 3; fact { p.v == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-if', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); if (k > 0) p.v = 3 else p.v = 4; fact { p.v == 3 || p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-index', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[0, 0, 0]; when (k >= 0 && k < 3) { a[k] = 5; a[2] = 7; fact { a[2] == 7 && (k == 2 || a[k] == 5) } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-index-either', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[0, 0, 0]; a[0] = 1; when (k >= 0 && k < 3) { a[k] = 2; fact { a[0] == 1 || a[0] == 2 } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-new-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array(5); a[1] = 3; fact { a[1] == 3 && a.Length == 5 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-text-param', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string) : void { when (s == "ab") { fact { s == "ab" && s.Length == 2 && s != "cd" } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("ab");\n', None),
    ('object-heap-match', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { match (k) { | 1 => k == 1 | 2 | 3 => k > 1 | _ => k != 1 } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-choice', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { (if (k > 0) k else 1) > 0 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', None),
    ('object-heap-text-match', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string) : void { match (s) { | "ab" => fact { s == "ab" } | _ => fact { s != "ab" } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("ab");\n', None),
    ('object-heap-no-alias', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q, q : Q) : void { p.v = 1; q.v = 2; fact { p.v == 1 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(M.S, M.S);\n', ['main.n:']),
    ('object-heap-no-alias-chain', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q) : void { p.n = p; p.n.v = 4; p.v = 5; fact { p.n.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(Q());\n', ['main.n:']),
    ('object-heap-no-chain-moves', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.n = Q(); p.n.v = 4; p.n = Q(); fact { p.n.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; p.Set(5); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-call-other', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q) : void { p.v = 4; S.Set(5); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(M.S);\n', ['main.n:']),
    ('object-heap-no-function', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q, f : void -> void) : void { p.v = 4; f(); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(M.S, () => M.S.v = 9);\n', ['main.n:']),
    ('object-heap-no-loop', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; mutable i = 0; while (i < 3) { fact { p.v == 4 } p.v = i; i++ } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-loop-after', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; mutable i = 0; while (i < 3) { p.v = i; i++ } fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-loop-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[4, 4]; a[0] = 4; mutable i = 0; while (i < 3) { a[0] = i; i++ } fact { a[0] == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-if', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; when (k > 0) p.v = 5; fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-if-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[4, 4]; a[0] = 4; when (k > 0) a[0] = 5; fact { a[0] == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-same-length', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array(5); def b = array(5); a[1] = 3; b[1] = 4; fact { b[1] == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-param-arrays', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(a : array[int], b : array[int]) : void { when (a.Length > 1 && b.Length > 1) { a[1] = 3; b[1] = 4; fact { a[1] == 3 } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(M.A, M.A);\n', ['main.n:']),
    ('object-heap-no-call-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[3, 1, 2]; a[0] = 3; System.Array.Sort(a); fact { a[0] == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-call-array-own', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; F() : void { A[0] = 9 } public Work(k : int) : void { A[0] = 3; def a = A; a[0] = 3; F(); fact { a[0] == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-ref-field', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; R(x : ref int) : void { x = 5 } public Work(k : int) : void { def p = Q(); p.v = 4; R(ref p.v); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-ref-item', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; R(x : ref int) : void { x = 5 } public Work(k : int) : void { def a = array[4, 4]; a[0] = 4; R(ref a[0]); fact { a[0] == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-lambda', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; def f() { p.v = 5 } def g = f; g(); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-local-function', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; def f(x) { p.v = x } f(3); f(6); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-mutable-local', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { mutable p = Q(); p.v = 4; p = Q(); fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-try', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); p.v = 4; try { p.v = 5; throw System.Exception() } catch { | _ => () } fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-try-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[4, 4]; a[0] = 4; try { a[0] = 5; throw System.Exception() } catch { | _ => () } fact { a[0] == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-index', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[0, 0, 0]; a[0] = 1; when (k >= 0 && k < 3) { a[k] = 2; fact { a[0] == 1 } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(0);\n', ['main.n:']),
    ('object-heap-no-out', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array[0]; fact { a[k] == 0 || true } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(4);\n', ['main.n:']),
    ('object-heap-no-unset', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q) : void { fact { p.v == 0 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(M.S);\n', ['main.n:']),
    ('object-heap-no-text', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string) : void { fact { s != "ab" } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("ab");\n', ['main.n:']),
    ('object-heap-no-text-two', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string, t : string) : void { fact { s != t } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("ab", "ab");\n', ['main.n:']),
    ('object-heap-no-text-length', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string) : void { when (s != null && s.Length == 2) { fact { s == "ab" } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("cd");\n', ['main.n:']),
    ('object-heap-no-text-same-length', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { "ab" == "cd" } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-same-length-object', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def a = array(5); def b = array(5); fact { !System.Object.ReferenceEquals(a, b) && a[0] == b[1] + 1 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-match', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { match (k) { | 1 => true | _ => false } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(2);\n', ['main.n:']),
    ('object-heap-no-match-none', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { match (k) { | 1 => true } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(2);\n', ['main.n:']),
    ('object-heap-no-match-writes', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; W(p : Q) : bool { p.v = 5; true } public Work(k : int) : void { def p = Q(); p.v = 4; fact { match (k) { | 1 => W(p) | _ => true } } fact { p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-choice', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { fact { (if (k > 0) k else 0) > 0 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(0);\n', ['main.n:']),
    ('object-heap-no-throws-match', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; T(x : int) : bool { when (x == 1) throw System.Exception(); true } public Work(k : int) : void { fact { match (k) { | 1 => T(k) | _ => true } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-throws-deep', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; T(x : int) : bool { when (x == 1) throw System.Exception(); true } T2(x : int) : bool { def r = T(x); true } public Work(k : int) : void { fact { T2(k) } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-if-cells', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { def p = Q(); if (k > 0) p.v = 3 else p.v = 4; fact { p.v == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(0);\n', ['main.n:']),
    ('object-heap-no-text-mixed', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(s : string) : void { when (s != "ab") { fact { s == "cd" } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work("x");\n', ['main.n:']),
    ('object-heap-no-static', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(k : int) : void { S.v = 4; S = Q(); fact { S.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-struct', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nstruct V { public mutable x : int; }\nmodule M { public Work() : void { mutable a = V(); a.x = 3; mutable b = a; b.x = 4; fact { b.x == 3 } } }\nM.Work();\n', ['main.n:']),
    ('object-heap-no-subclass', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nclass D : Q { public mutable z : int; }\nmodule M { public Work(p : Q, d : D) : void { p.v = 1; d.v = 2; fact { p.v == 1 } } }\ndef d = D(); M.Work(d, d);\n', ['main.n:']),
    ('object-heap-no-cast', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q) : void { def o = p : object; p.v = 1; (o :> Q).v = 2; fact { p.v == 1 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(Q());\n', ['main.n:']),
    ('object-heap-no-indexed-object', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int];  public Work(p : Q) : void { def a = array[p]; a[0].v = 3; p.v = 4; fact { a[0].v == 3 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(Q());\n', ['main.n:']),
    ('object-heap-no-two-dim', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { public Work(a : array[2, int]) : void { a[0, 0] = 1; a[0, 0] = 2; fact { a[0, 0] == 1 } } }\nM.Work(array(2, 2));\n', ['main.n:']),
    ('object-heap-no-byte', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nmodule M { public Work(a : array[byte], n : int) : void { when (a.Length > 0) { a[0] = unchecked((n :> byte)); fact { a[0] == n } } } }\nM.Work(array(2), 300);\n', ['main.n:']),
    ('object-heap-no-writes-array', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; W(x : array[int]) : bool { x[0] = 5; true } public Work(k : int) : void { def a = array[1, 2]; a[0] = 1; fact { W(a) && a[0] == 1 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-writes-array-after', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; W(x : array[int]) : bool { x[0] = 5; true } public Work(k : int) : void { def a = array[1, 2]; a[0] = 1; fact { W(a) } fact { a[0] == 1 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-writes-array-before', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; W(x : array[int]) : bool { x[0] = 5; true } public Work(k : int) : void { def a = array[1, 2]; when (a[0] == 1) { fact { a[0] == 1 && W(a) } fact { a[0] == 1 } } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-heap-no-writes-field-inside', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable w : int; public mutable n : Q; public Set(x : int) : void { v = x } }\nmodule M { public mutable S : Q; public mutable A : array[int]; W(p : Q) : bool { p.v = 5; true } public Work(k : int) : void { def p = Q(); fact { W(p) && p.v == 4 } } }\nM.S = Q(); M.A = array[1, 2, 3]; M.Work(1);\n', ['main.n:']),
    ('object-self-method', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { p.v = 3; fact { p.Low() } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', None),
    ('object-self-deep', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { p.v = 3; fact { p.Deep() } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', None),
    ('object-self-getter', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { p.v = 3; fact { p.V == 3 } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', None),
    ('object-self-result', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { p.v = 3; def r = p.Low(); fact { r } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', None),
    ('object-self-straight-self', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { def r = p.Straight(p); fact { r == 2 } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', None),
    ('object-self-no-swap', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q, o : Q) : void { when (p != null) { def r = p.Swap(o); fact { r == 1 } } } }\ndef q = Q(); q.n = q; M.Work(q, q);\n', ['main.n:']),
    ('object-self-no-straight', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q, o : Q) : void { when (p != null && o != null) { def r = p.Straight(o); fact { r == 1 } } } }\ndef q = Q(); q.n = q; M.Work(q, q);\n', ['main.n:']),
    ('object-self-no-low', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { p.v = 7; fact { p.Low() } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', ['main.n:']),
    ('object-self-no-low-alias', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q, o : Q) : void { when (p != null && o != null) { p.v = 3; o.v = 7; fact { p.Low() } } } }\ndef q = Q(); q.n = q; M.Work(q, q);\n', ['main.n:']),
    ('object-self-no-low-unknown', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null) { fact { p.V == 1 } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', ['main.n:']),
    ('object-self-no-next', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\nclass Q { public mutable v : int; public mutable n : Q; public Low() : bool { v < 5 } public Deep() : bool { Low() } public V : int { get { def r = v; r } } public Swap(o : Q) : int { when (o != null) { o.v = 1; v = 2 } if (o == null) 1 else o.v } public Keep(o : Q) : int { when (o != null) { o.v = 1; v = 1 } if (o == null) 1 else o.v } public Straight(o : Q) : int { o.v = 1; v = 2; o.v } public Next() : bool { n == null || n.v < 5 } }\nmodule M { public Work(p : Q) : void { when (p != null && p.n != null) { p.n.v = 3; p.v = 9; fact { p.Next() } } } }\ndef q = Q(); q.n = q; M.Work(q);\n', ['main.n:']),
    ('object-self-race', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nclass Q { public mutable v : int; public Low() : bool { v < 5 } }\nmodule M {\n  public Work(p : Q) : void { when (p != null) { p.v = 3; fact { p.Low() } } }\n}\ndef q = Q();\ndef t = System.Threading.Thread(() => { q.v = 9 });\nt.Start();\nM.Work(q);\nt.Join();\n', ['logic race', 'p.v']),
    # effects: a handler that goes on as its last step, one that ends what it handles, and an answer nothing is known of
    ('effect-goes-on', 'effect Ask { tell(x : int) : int; }\nA(n : int) : int { mutable r = 0; when (n > 0 && n < 9) { r = handle { def k = perform Ask.tell(n); k + 1 } with { Ask.tell(x, resume) => resume(x + 5) }; fact { r == n + 6 } } r }\nSystem.Console.WriteLine(if (A(1) == 7) "ran" else "no");\n', None),
    ('effect-ends', 'effect Ask { tell(x : int) : int; }\nB(n : int) : int { mutable r = 0; when (n > 0 && n < 9) { r = handle { if (n > 4) { def k = perform Ask.tell(n); k + 1 } else 3 } with { Ask.tell(x, resume) => x }; fact { n > 4 || r == 3 } fact { r == 3 || r == n } } r }\nSystem.Console.WriteLine(if (B(5) == 5) "ran" else "no");\n', None),
    ('no-effect-ends', 'effect Ask { tell(x : int) : int; }\nC(n : int) : int { mutable r = 0; when (n > 0 && n < 9) { r = handle { def k = perform Ask.tell(n); k + 1 } with { Ask.tell(x, resume) => x }; fact { r == n + 1 } } r }\nSystem.Console.WriteLine(C(1));\n', ['main.n:2:', 'cannot prove the fact']),
    ('no-effect-unknown', 'effect Ask { ask() : int; }\nL(n : int) : int { def k = perform Ask.ask(); fact { k == 5 } n + k }\nSystem.Console.WriteLine(handle { L(1) } with { Ask.ask(resume) => resume(6) });\n', ['main.n:2:', 'cannot prove the fact']),
    # one element written through a call, an array by two names, and an index that cannot run over
    ('element-call', 'rule Own { exclusive; }\nPut(a[Own] : array[int], i : int, v : int) : void { when (a != null && i >= 0 && i < a.Length) a[i] = v }\nGo(a[Own] : array[int]) : void { when (a != null && a.Length == 4) { a[2] = 5; Put(a, 1, 9); fact { a[2] == 5 } } }\nGo(array[1, 2, 3, 4]);\nSystem.Console.WriteLine("ran");\n', None),
    ('no-element-call', 'rule Own { exclusive; }\nPut(a[Own] : array[int], i : int, v : int) : void { when (a != null && i >= 0 && i < a.Length) a[i] = v }\nGo(a[Own] : array[int], i : int) : void { when (a != null && a.Length == 4) { a[2] = 5; Put(a, i, 9); fact { a[2] == 5 } } }\nGo(array[1, 2, 3, 4], 2);\n', ['main.n:3:', 'cannot prove the fact']),
    ('no-two-names', 'Go(d : array[int], s : array[int]) : void { when (d != null && s != null && d.Length > 0 && s.Length > 0 && s[0] == 3) { d[0] = 7; fact { s[0] == 3 } } }\nGo(array[1], array[3]);\n', ['main.n:1:', 'cannot prove the fact']),
    ('product-of-sums', 'E(a : int, b : int) : void { when (a >= -1000 && a <= 1000 && b >= -1000 && b <= 1000) { def r = (a + b) * (a + b); fact { r <= 4000000 && r >= 0 } } }\nE(2, 3);\nSystem.Console.WriteLine("ran");\n', None),
    # fact in a file: about its variables
    ('file-fact', 'mutable total : int = 5;\nmutable cap : int = 10;\nfact { total <= cap }\nAdd(n : int) : void { when (n >= 0 && n <= cap - total) total = total + n }\n'
     'Run() : void { Add(3); System.Console.WriteLine(if (total == 8) "ran" else "no") }\nRun();\n', None),
    ('file-fact-false', 'mutable total : int = 5;\nfact { total >= 0 }\nAdd(n : int) : void {\n  total = n\n}\n' + RUN, ['main.n:4:', 'may break the fact']),
    ('file-fact-start', 'mutable total : int = 0 - 5;\nfact { total >= 0 }\n' + RUN, ['may break the fact']),
    ('file-fact-top-level', 'mutable total : int = 5;\nfact { total >= 0 }\nLook() : void { System.Console.WriteLine(total) }\ntotal = 0 - 1;\nLook();\ntotal = 2;\n' + RUN, ['main.n:4:', 'may break the fact']),
    # assume: used at once, owed by every call; goal: where a block ends, never used; a file's variables in a method
    ('owe-paid', DIV + '_ = Div(6, 3);\n' + RUN, None),
    ('owe-broken', DIV + '_ = Div(6, 0);\n' + RUN, ['main.n:6:', "this call breaks `b > 0'", 'line 2']),
    ('owe-guarded', IMP + DIV + 'Go(n : int) : void { when (n > 5) _ = Div(1, n) }\nGo(3);\n' + RUN, None),
    ('owe-passed', DIV + 'Go(n : int) : int { Div(1, n) }\n_ = Go(3);\n' + RUN, None),
    ('owe-passed-broken', DIV + 'Go(n : int) : int { Div(1, n) }\n_ = Go(-3);\n' + RUN, ['main.n:7:', 'breaks', "in `Go' at line 6"]),
    ('owe-unknown', IMP + ID + DIV + '_ = Div(1, Id(4));\n' + RUN, ['main.n:8:', 'does not show', 'the program starts there']),
    ('owe-checked', IMP + ID + DIV + 'def k = Id(4);\nwhen (k > 0) _ = Div(1, k);\n' + RUN, None),
    ('owe-nothing', ID + 'F() : int { def c = Id(2); assume { c > 0 } c }\n_ = F();\n' + RUN, ['main.n:2:', "cannot prove the assumption `c > 0'", 'given nothing']),
    ('owe-local', ID + 'F(n : int) : int { def c = Id(2); assume { c > 0 } c + n - n }\n_ = F(1);\n' + RUN, ['main.n:2:', 'says anything about it']),
    ('owe-computed', 'F(a : int, b : int) : int { def c = a / 2 + b; assume { c > 10 } c }\n_ = F(20, 1);\n' + RUN, None),
    ('owe-computed-broken', 'F(a : int, b : int) : int { def c = a / 2 + b; assume { c > 10 } c }\n_ = F(20, 0);\n' + RUN, ['main.n:2:', 'breaks']),
    ('owe-path', 'F(a : int, b : int) : int { if (a > 0) { assume { b > 0 } b } else 0 }\n_ = F(0, -5);\n_ = F(1, 5);\n' + RUN, None),
    ('owe-path-broken', 'F(a : int, b : int) : int { if (a > 0) { assume { b > 0 } b } else 0 }\n_ = F(1, -5);\n' + RUN, ['main.n:2:', 'breaks']),
    ('owe-value', DIV + 'def f = Div;\n_ = f(1, 2);\n' + RUN, ['main.n:6:', 'used as a value']),
    ('owe-lambda', IMP + DIV + 'def f = x => if (x > 0) Div(1, x) else 0;\n_ = f(2);\n' + RUN, None),
    ('owe-lambda-broken', IMP + DIV + 'def f = (x : int) => Div(1, x);\n_ = f(2);\n' + RUN, ['main.n:7:', 'does not show']),
    ('owe-self', 'Down(n : int, k : int) : int { assume { k > 0 } if (n <= 0) k else Down(n - 1, k) }\n_ = Down(5, 1);\n' + RUN, None),
    ('owe-self-broken', 'Down(n : int, k : int) : int { assume { k > 0 } if (n <= 0) k else Down(n - 1, k - 1) }\n_ = Down(5, 1);\n' + RUN, ['main.n:1:']),
    ('owe-mutual', 'A(n : int, k : int) : int { assume { k > 0 } if (n <= 0) k else B(n - 1, k) }\nB(n : int, k : int) : int { if (n <= 0) 0 else A(n - 1, k) }\n_ = B(5, 1);\n' + RUN, None),
    ('owe-mutual-broken', 'A(n : int, k : int) : int { assume { k > 0 } if (n <= 0) k else B(n - 1, k) }\nB(n : int, k : int) : int { if (n <= 0) 0 else A(n - 1, k) }\n_ = B(5, 0);\n' + RUN, ['main.n:3:', 'breaks']),
    ('owe-loop', IMP + DIV + 'mutable s = 0;\nfor (mutable i = 1; i < 5; i++) s += Div(10, i);\n' + RUN, None),
    ('owe-loop-broken', IMP + DIV + 'mutable s = 0;\nfor (mutable i = 0; i < 5; i++) s += Div(10, i);\n' + RUN, ['main.n:8:']),
    ('owe-ctor', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\n_ = P(3);\n' + RUN, None),
    ('owe-ctor-broken', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\n_ = P(0);\n' + RUN, ['main.n:2:', 'breaks']),
    ('owe-base', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\nclass Q : P { public this() { base(1) } }\n_ = Q();\n' + RUN, None),
    ('owe-base-broken', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\nclass Q : P { public this() { base(0) } }\n_ = Q();\n' + RUN, ['main.n:2:', 'breaks']),
    ('owe-init', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\nclass Q { public p : P = P(1); }\n_ = Q();\n' + RUN, None),
    ('owe-init-broken', 'class P { public N : int; public this(n : int) { assume { n > 0 } N = n } }\nclass Q { public p : P = P(0); }\n_ = Q();\n' + RUN, ['main.n:2:']),
    ('owe-virtual', 'class P { public virtual F(n : int) : int { n } }\nclass Q : P { public override F(n : int) : int { assume { n > 0 } n } }\n_ = Q().F(1);\n' + RUN, ['main.n:2:', 'overrides or implements']),
    ('owe-method', 'class P { public F(n : int) : int { assume { n > 0 } n } }\n_ = P().F(1);\n' + RUN, None),
    ('owe-method-broken', 'class P { public F(n : int) : int { assume { n > 0 } n } }\n_ = P().F(-1);\n' + RUN, ['main.n:2:', 'breaks']),
    ('owe-array', 'F(a : array[int]) : int { assume { a != null && a.Length > 0 } a[0] }\n_ = F(array[1, 2]);\n' + RUN, None),
    ('owe-array-broken', 'F(a : array[int]) : int { assume { a != null && a.Length > 0 } a[0] }\n_ = F(array(0));\n' + RUN, ['main.n:2:']),
    ('owe-after', 'F(n : int) : int { assume { n > 0 } n }\nG(n : int) : int { def r = F(n); if (n > 0) r else 0 }\n_ = G(-1);\n' + RUN, ['main.n:3:', 'breaks']),
    ('owe-property', IMP + 'F(n : int) : int { assume { n > 0 } n }\nproperty { F(x) > 0 }\n' + RUN, None),
    ('owe-throws', IMP + 'F(n : int) : int { assume { n > 0 } n }\nG(n : int) : int { when (n <= 0) throw System.Exception("n"); F(n) }\n_ = G(1);\n' + RUN, None),
    ('assume-later', 'G(n : int) : int { if (n < 3) 3 else n }\nassume { G(x) >= 0 }\nproperty { G(x) >= 3 }\n' + RUN, None),
    ('assume-unread', ID + 'assume { Id(x) >= 0 }\nH(n : int) : int { def g = Id(n); fact { g >= 0 } g }\n' + RUN, ['main.n:2:', 'cannot prove the assumption']),
    ('assume-circle', ID + 'assume { Id(x) >= 0 }\nassume { Id(x) >= 0 }\n' + RUN, ['main.n:2:', 'main.n:3:']),
    ('goal-end', IMP + 'F(n : int) : int {\n  mutable k = -5;\n  goal { k >= 0 }\n  k = if (n > 0) n else 0;\n  k\n}\n' + RUN, None),
    ('goal-missed', IMP + 'F(n : int) : int {\n  mutable k = 0;\n  goal { k >= 0 }\n  k = n;\n  k\n}\n' + RUN, ['main.n:4:', 'does not reach the goal', 'n = -']),
    ('goal-return', IMP + 'F(n : int) : int {\n  mutable k = -5;\n  goal { k >= 0 }\n  when (n > 3) return 1;\n  k = 2;\n  k\n}\n' + RUN, ['main.n:4:', 'does not reach the goal']),
    ('goal-throw', IMP + 'F(n : int) : int {\n  mutable k = -5;\n  goal { k >= 0 }\n  when (n > 3) throw System.Exception("a");\n  k = 2;\n  k\n}\n' + RUN, None),
    ('goal-round', IMP + 'F(n : int) : int {\n  mutable s = 0;\n  for (mutable i = 0; i < n; i++) {\n    goal { s >= 0 }\n    s = s - 1;\n    s = 7\n  }\n  s\n}\n' + RUN, None),
    ('goal-unused', IMP + 'F(n : int) : int {\n  goal { n > 0 }\n  fact { n > 0 }\n  n\n}\n' + RUN, ['main.n:4:', 'cannot prove the fact']),
    ('shared-write', IMP + 'mutable t : int = 0;\nF() : void { t = 3; fact { t == 3 } }\nF();\n' + RUN, None),
    ('shared-other', IMP + 'mutable t : int = 0;\nmutable u : int = 0;\nG() : void { u = 9 }\nF() : void { t = 3; G(); fact { t == 3 } }\nF();\n' + RUN, None),
    ('shared-called', IMP + 'mutable t : int = 0;\nG() : void { t = 9 }\nF() : void { t = 3; G(); fact { t == 3 } }\nF();\n' + RUN, ['main.n:4:', 'fact']),
    ('shared-lambda', IMP + 'mutable t : int = 0;\nF() : void { t = 3; def g() : void { t = 5 } g(); fact { t == 3 } }\nF();\n' + RUN, ['main.n:3:', 'fact']),
    ('shared-standing', IMP + 'mutable t : int = 0;\nF() : void { t = 3; fact { t == 3 }\n t = 4 }\nF();\n' + RUN, ['main.n:4:', 'may break']),
    ('shared-ref', IMP + 'mutable t : int = 0;\nR(x : ref int) : void { x = 9 }\nF() : void { t = 3; R(ref t); fact { t == 3 } }\nF();\n' + RUN, ['main.n:4:', 'fact']),
    ('shared-loop', IMP + 'mutable t : int = 0;\nF(n : int) : void { t = 3; for (mutable i = 0; i < n; i++) t = i; fact { t == 3 } }\nF(1);\n' + RUN, ['main.n:3:', 'fact']),
    ('shared-loop-other', IMP + 'mutable t : int = 0;\nF(n : int) : void { t = 3; mutable s = 0; for (mutable i = 0; i < n; i++) s = i; fact { t == 3 } }\nF(1);\n' + RUN, None),
    ('shared-given', IMP + 'mutable t : int = 0;\nCall(f : void -> void) : void { f() }\nF() : void { t = 3; Call(() => t = 4); fact { t == 3 } }\nF();\n' + RUN, ['main.n:4:', 'fact']),
    ('shared-unknown', IMP + 'mutable t : int = 0;\nF() : void { fact { t >= 0 } }\nF();\n' + RUN, ['main.n:3:', 'cannot prove']),
    ('shared-thread', IMP + 'using System.Threading;\nmutable t : int = 0;\nF() : void { t = 3; System.Console.Write(""); fact { t == 3 } }\nG() : void { t = 5 }\ndef w = Thread(G); w.Start(); F(); w.Join();\n' + RUN, ['logic race', 'line 4']),
    ('shared-other-type', IMP + 'class S { public static mutable N : int = 4; }\nF() : void { S.N = 2; fact { S.N == 2 } }\nF();\n' + RUN, None),
    ('shared-first-use', IMP + 'class S { public static mutable N : int = Go(); static Go() : int { T.V = 9; 1 } }\nclass T { public static mutable V : int; }\nF() : void { T.V = 2; def a = S.N; fact { T.V == 2 || a > 9 } }\nF();\n' + RUN, ['main.n:4:', 'fact']),
    ('first-use-object', IMP + 'class O { public mutable V : int; public static mutable It : O = O(); }\nclass S { public static mutable N : int = Go(); static Go() : int { O.It.V = 9; 1 } }\nF(o : O) : void { when (o != null) { o.V = 2; def a = S.N; fact { o.V == 2 || a > 9 } } }\nF(O.It);\n' + RUN, ['main.n:4:', 'fact']),
    ('first-use-array', IMP + 'class O { public static It : array[int] = array(3); }\nclass S { public static mutable N : int = Go(); static Go() : int { O.It[0] = 9; 1 } }\nF(o : array[int]) : void { when (o != null && o.Length > 2) { o[0] = 2; def a = S.N; fact { o[0] == 2 || a > 9 } } }\nF(O.It);\n' + RUN, ['main.n:4:', 'fact']),
    ('fact-top-nested', IMP + 'mutable t : int = 1;\nwhen (t > 0) { t = 5; fact { t == 5 } }\n' + RUN, None),
    ('goal-file', 'mutable total : int = -1;\ngoal { total == 4 }\ntotal = 4;\n' + RUN, None),
    ('goal-file-missed', 'mutable total : int = -1;\ngoal { total == 4 }\ntotal = 5;\n' + RUN, ['main.n:2:', 'goal']),
    ('goal-general', 'G(n : int) : int { if (n < 3) 3 else n }\ngoal { G(x) >= 3 }\n' + RUN, None),
    ('goal-general-unused', ID + 'goal { Id(x) >= 0 }\nH(n : int) : int { def g = Id(n); fact { g >= 0 } g }\n' + RUN, ['main.n:2:', 'cannot prove the goal']),
    ('goal-not-run', 'goal { 10 / x == 10 / x || x == 0 }\n' + RUN, 'any'),
    ('goal-is-name', 'goal(n : int) : int { n }\ndef assume = goal(3);\nif (assume == 3) System.Console.WriteLine("ran") else ();\n', None),
    # the words are names everywhere else
    ('words-are-names', 'fact(n : int) : int { if (n <= 1) 1 else n * fact(n - 1) }\nproperty(s : string) : string { s }\n'
     'Run() : void { def assume = 1; def fact2 = fact(5); System.Console.WriteLine(if (fact2 + assume == 121) property("ran") else "no") }\nRun();\n', None),
]


def build(name, source, *extra):
    d = work / name; d.mkdir()
    shutil.copy(tc / 'Nemerle.dll', d)  # (a check that stays in the code throws the library's exception)
    (d / 'main.n').write_text(('using Nemerle.Assertions;\n' if 'requires' in source else '') + source)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(d / 'main.n'), '-out:' + str(d / 'main.exe'), '-target-references:' + str(tc / 'references'),
                        '-no-color', *extra], capture_output=True, text=True, timeout=300, cwd=d)
    return d, r.returncode, r.stdout + r.stderr


def check(name, ok, detail=''):
    print(('PASS: ' if ok else 'FAIL: ') + name + ('' if ok else '\n' + detail[-1500:]), flush=True)
    if not ok:
        failed.append(name)


def attempt(case):
    d, code, out = build(case[0], case[1])
    ran = subprocess.run(['dotnet', str(d / 'main.exe')], capture_output=True, text=True, timeout=60) if case[2] is None and code == 0 else None
    return code, out, ran


if a.only:
    CASES = [c for c in CASES if c[0].startswith(tuple(a.only.split(',')))]
# (each case is a compile of its own: several at once, reported in order)
with concurrent.futures.ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
    results = list(pool.map(attempt, CASES))
for (name, source, expected), (code, out, ran) in zip(CASES, results):
    if expected == 'any':
        check(name, code in (0, 1) and 'nhandled' not in out, out)
    elif expected is None:
        check(name, code == 0 and ran.returncode == 0 and (ran.stdout.strip() == 'ran' or name.startswith('object-')), out + (ran.stdout + ran.stderr if ran else ''))
    else:
        check(name, code != 0 and all(e in out for e in expected), out)

if a.only and 'files' not in a.only:
    raise SystemExit('Failed: ' + ', '.join(failed) if failed else 0)

# (a fact over more than one file, and in a library)
def several(name, files, *extra):
    d = work / name; d.mkdir(exist_ok=True)
    shutil.copy(tc / 'Nemerle.dll', d)
    for f, text in files.items():
        (d / f).write_text(text)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), *[str(d / f) for f in files], '-out:' + str(d / ('main.dll' if '-t:library' in extra else 'main.exe')),
                        '-target-references:' + str(tc / 'references'), '-no-color', *extra], capture_output=True, text=True, timeout=300, cwd=d)
    return r.returncode, r.stdout + r.stderr


BANK = 'public class Account { public mutable Money : int; fact { Money >= 0 } }\npublic mutable total : int = 1;\nfact { total > 0 }\n'
OPEN = 'public class A { public mutable B : int; fact { B >= 0 } }\n'
KEPT = 'public class A { public B : int { get; private set; }\n fact { B >= 0 }\n public Set(n : int) : void { when (n > 0) B = n } }\n'
GOOD = 'using bank;\nPay(a : Account, n : int) : void { when (n > 0) { a.Money = n; bank.total = n } }\n' + RUN
BAD = 'using bank;\nPay(a : Account, n : int) : void {\n  a.Money = n;\n  bank.total = n\n}\n' + RUN
for name, extra in (('files', []), ('files-parallel', ['-parallel']), ('files-incremental', ['-incremental:' + str(work / 'state')])):
    code, out = several(name, {'main.n': GOOD, 'bank.n': BANK}, *extra)
    check(name, code == 0, out)
    code, out = several(name, {'main.n': BAD, 'bank.n': BANK}, *extra)
    check(name + ': a write in another file', code != 0 and 'main.n:3:' in out and 'main.n:4:' in out and 'may break the fact' in out, out)
    # (only the file with the fact changes)
    code, out = several(name, {'main.n': GOOD, 'bank.n': BANK.replace('Money >= 0', 'Money >= 5')}, *extra)
    check(name + ': a stronger fact', code != 0 and 'Money >= 5' in out, out)
code, out = several('library-open', {'main.n': OPEN}, '-t:library')
check('library-open', code != 0 and 'programs that use this library' in out, out)
code, out = several('library-kept', {'main.n': KEPT}, '-t:library')
check('library-kept', code == 0, out)
code, out = several('class-report', {'main.n': KEPT + RUN}, '-prove:' + str(work / 'class-out'))
check('class-report', code == 0 and 'all 1 obligations proved' in out, out)

# a library's DLL says what its methods promise and what they change
OPS = '''using Nemerle.Collections;
public rule Own { exclusive; }
public class Box { public mutable N : int; public mutable Other : int; }
public module Ops
{
  public Set(b : Box, v : int) : void [requires b != null, ensures b.N == v] { b.N = v }
  public Up(b : Box) : void [requires b != null && b.N < 100, ensures b.N == old(b.N) + 1] { b.N = b.N + 1 }
  public Pick(a[Own] : array[int], i : int) : int [requires a != null && 0 <= i && i < a.Length, ensures value == a[i]] { a[i] }
  public Put(a[Own] : array[int], i : int, v : int) : void [requires a != null && 0 <= i && i < a.Length, writes a, ensures a[i] == v] { a[i] = v }
  public Look(b : Box) : void { when (b != null) System.Console.Write(b.N - b.N) }
  public Clear(a[Own] : array[int]) : void [requires a != null, writes a, ensures a.:ForAll(x => x == 0)] { for (mutable i = 0; i < a.Length; i++) a[i] = 0 }
  Any() : void { fact { 1 + 1 == 2 } }
}
'''
USES = [
    ('set', 'Go(b : Box) : void { when (b != null) { b.Other = 3; Ops.Set(b, 7); fact { b.N == 7 }; fact { b.Other == 3 } } }', True),
    ('up', 'Go(b : Box) : void { when (b != null) { b.Other = 3; Ops.Set(b, 7); Ops.Up(b); fact { b.N == 8 }; Ops.Look(b); fact { b.Other == 3 } } }', True),
    ('pick', 'Go(a[Own] : array[int]) : void { when (a != null && a.Length == 4) { def r = Ops.Pick(a, 1); fact { r == a[1] } } }', True),
    ('clear', 'Go(a[Own] : array[int]) : void { when (a != null && a.Length == 4) { Ops.Clear(a); fact { a[2] == 0 } } }', True),
    ('put', 'Go(a[Own] : array[int]) : void { when (a != null && a.Length == 4) { a[2] = 5; Ops.Put(a, 1, 9); fact { a[1] == 9 }; fact { a[2] == 5 } } }', True),
    ('no-set', 'Go(b : Box) : void { when (b != null) { b.N = 1; Ops.Set(b, 7); fact { b.N == 1 } } }', False),
    ('no-up', 'Go(b : Box) : void { when (b != null) { Ops.Up(b); fact { b.N < 100 } } }', False),
    ('no-clear', 'Go(a[Own] : array[int]) : void { when (a != null && a.Length == 4 && a[1] == 5) { Ops.Clear(a); fact { a[1] == 5 } } }', False),
    ('no-other', 'Go(b : Box, c : Box) : void { when (b != null && c != null) { c.N = 1; Ops.Set(b, 7); fact { c.N == 1 } } }', False),
    ('no-put', 'Go(a[Own] : array[int], i : int) : void { when (a != null && a.Length == 4 && i >= 0 && i < 4) { a[2] = 5; Ops.Put(a, i, 9); fact { a[2] == 5 } } }', False),
]
d = work / 'promises'; d.mkdir()
(d / 'ops.n').write_text(OPS)
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(d / 'ops.n'), '-t:library', '-out:' + str(d / 'ops.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                   capture_output=True, text=True, timeout=300, cwd=d)
check('library-promises', r.returncode == 0, r.stdout + r.stderr)


def used(case):
    name, code_, good = case
    _, code, out = build('library-' + name, 'using ops;\nmodule M {\n' + code_ + '\npublic Main() : void { System.Console.WriteLine("ran") }\n}\n', '-r:' + str(d / 'ops.dll'))
    check('library-' + name, code == 0 if good else code != 0 and 'main.n:3:' in out and 'cannot prove the fact' in out, out)


with concurrent.futures.ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
    list(pool.map(used, USES))

# (the whole program unchecked)
d, code, out = build('no-unchecked-program', 'W(n : int) : int { n + 1 }\nproperty { W(x) > x }\n' + RUN, '-checked-')
check('no-unchecked-program', code != 0 and 'x = 2147483647' in out, out)
d, code, out = build('no-unchecked-ensures', 'using Nemerle.Imperative;\nusing Nemerle.Assertions;\nW(n : int) : int ensures value > n { unchecked { n + 1 } }\n' + RUN,
                     '-prove:' + str(work / 'unchecked-out'))
check('no-unchecked-ensures', code != 0 and 'cannot prove that `W\' ensures `value > n\': it is false for n = 2147483647' in out, out)

# a proof that rests on an assumption says so, and that every call shows it
d, code, out = build('assuming', DIV + '_ = Div(6, 3);\n' + RUN, '-prove:' + str(work / 'assuming-out'))
text = (work / 'assuming-out' / 'proof.txt').read_text() if (work / 'assuming-out' / 'proof.txt').exists() else ''
check('assuming', code == 0 and 'every call here shows `b > 0\' (assumed at line 2) first' in text, out + text[-800:])

# a library's assumptions are owed by the programs that call it, also by one that claims nothing; other languages must
# use a method made for them
d = work / 'owing'; d.mkdir()
(d / 'ops.n').write_text('''public module Ops
{
  public Div(a : int, b : int) : int { assume { b > 0 } a / b }
  public Safe(a : int, b : int) : int { if (b > 0) Div(a, b) else 0 }
  public Deep(a : int, b : int) : int { Div(a, b - 1) }
}
''')
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(d / 'ops.n'), '-t:library', '-out:' + str(d / 'ops.dll'), '-target-references:' + str(tc / 'references'), '-no-color'],
                   capture_output=True, text=True, timeout=300, cwd=d)
check('owing-library', r.returncode == 0, r.stdout + r.stderr)
check('owing-library: no paths of this computer', str(work).encode() not in (d / 'ops.dll').read_bytes())
for name, body, says in [('good', '_ = Ops.Div(4, 2); _ = Ops.Deep(4, 2)', None), ('broken', '_ = Ops.Div(4, 0)', 'breaks `b > 0\''),
                         ('deep', '_ = Ops.Deep(4, 1)', 'in `Deep\' at line 5'), ('safe', '_ = Ops.Safe(4, 0)', None), ('value', 'def f = Ops.Div; _ = f(1, 2)', 'used as a value')]:
    _, code, out = build('owing-' + name, 'using ops;\nmodule M { public Main() : void {\n' + body + '; System.Console.WriteLine("ran") } }\n', '-r:' + str(d / 'ops.dll'))
    check('owing-' + name, code == 0 if says is None else code != 0 and 'main.n:3:' in out and says in out, out)
csc = None
for line in subprocess.run(['dotnet', '--list-sdks'], capture_output=True, text=True).stdout.splitlines():
    version, root = line.split(' ', 1)
    candidate = pathlib.Path(root.strip('[]')) / version / 'Roslyn' / 'bincore' / 'csc.dll'
    csc = candidate if candidate.exists() else csc
for call, allowed in (('Div', False), ('Deep', False), ('Safe', True)):
    (d / 'use.cs').write_text('public static class Use { public static void Main() { System.Console.WriteLine(ops.Ops.' + call + '(4, 2)); } }\n')
    r = subprocess.run(['dotnet', str(csc), '-nologo', '-target:exe', '-out:' + str(d / 'use.dll'), *['-r:' + str(x) for x in sorted((tc / 'references').glob('*.dll'))],
                        '-r:' + str(tc / 'Nemerle.dll'), '-r:' + str(d / 'ops.dll'), str(d / 'use.cs')], capture_output=True, text=True, timeout=120)
    check('owing-csharp-' + call, r.returncode == 0 if allowed else r.returncode != 0 and 'NemerleAssumptions' in r.stdout, r.stdout + r.stderr)

# the report: what a proof rests on, and Lean's agreement on the obligations
d, code, out = build('report', 'using Nemerle.Imperative;\n' + SUM + DOUBLE + 'property { Sum(x) >= 0; Half(Double(x)) == x; Sum(10) == 55; (unchecked { x + 1 }) > x || x == 2147483647; (unchecked { (unchecked { x + 100 }) - 100 }) == x }\n' + RUN, '-prove:' + str(work / 'report-out'))
text = (work / 'report-out' / 'proof.txt').read_text() if code == 0 else ''
check('report', 'induction' in text and 'NOT PROVED' not in text, out + text[-800:])
d, code, out = build('report-ends', SUM + 'F(n : int) : int { def s = Sum(n); fact { s == s } s }\n' + RUN, '-prove:' + str(work / 'report-ends-out'))
ends = (work / 'report-ends-out' / 'proof.txt').read_text() if code == 0 else ''
check('report: a call that is not shown to end is not said to', 'Terminates: not shown' in ends and 'Terminates: yes' not in ends, out + ends[-800:])
if a.lean and code == 0:
    r = subprocess.run([a.lean, str(work / 'report-ends-out' / 'proof.lean')], capture_output=True, text=True)
    check('report-ends: Lean agrees', r.returncode == 0, r.stdout)
    r = subprocess.run([a.lean, str(work / 'report-out' / 'proof.lean')], capture_output=True, text=True)
    check('report: Lean agrees', r.returncode == 0, r.stdout)

if failed:
    raise SystemExit('Failed: ' + ', '.join(failed))
print('All claim checks passed.')
