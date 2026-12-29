#!/usr/bin/env python3
"""`fact { e }', `property { e }' and `assume { e }': what each proves, what each rejects (and where the error is), and that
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
    # assume: tested; kept only while nothing contradicts it
    ('assume-false', DOUBLE + 'assume { Double(x) < 100 }\n' + RUN, ['main.n:3:', 'the assume', 'x = 100']),
    ('assume-open', 'F(a : int, b : int) : int requires a > 0 && a < 1000 && b > 0 && b < 1000 { def c = a * b; assume { c != 999983 } c }\n' + RUN, 'any'),
    ('property-and', SUM + 'property { Sum(x) >= 0 && Sum(x) >= 0 - 1 }\n' + RUN, None),
    # what must never be accepted
    ('no-endless-self', 'Bad(n : int) : int { Bad(n) + 1 }\nproperty { Bad(x) == 0 }\n' + RUN, ['main.n:2:', 'can never be evaluated']),
    ('no-endless-up', 'Up(n : int) : int { Up(n + 1) }\nproperty { Up(x) == 5 }\n' + RUN, ['main.n:2:', 'could not rule out']),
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
     'property { W(x) > x || x == 2147483647 }\nproperty { W(x) == x + 1 }\n' + RUN, None),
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
    ('object-assume', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { Clear(); assume { b < 5 } b }\n Clear() : void { b = 0; WriteLine("c") }\n}\n\nmodule M { Main() : void { WriteLine(A().F(1)) } }\n', None),
    ('object-assumeuse', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : int { Clear(); assume { b < 5 } fact { b < 9 } b }\n Clear() : void { b = 0; WriteLine("c") }\n}\n\nmodule M { Main() : void { WriteLine(A().F()) } }\n', None),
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
    ('object-no-assumefalse', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { assume { x < 5 } x }\n}\n\nmodule M { Main() : void { WriteLine(A().F(7)) } }\n', ['the assumption']),
    ('object-no-overflow', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { fact { x + 1 > x } x }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-afterthrow', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F(x : int) : int { try { b = 1; WriteLine(x); b = 2; } catch { | _ is System.Exception => () } fact { b == 2 } b }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
    ('object-no-struct', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic struct P { public mutable x : int; public F() : void { x = 5; Z(); fact { x == 5 } } Z() : void { x = 1 } }\nmodule M { Main() : void { { mutable p = P(); p.F() } } }\n', ['the fact']),
    ('object-no-otherwise', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Low(n : int) : int ensures value <= 10 otherwise WriteLine("no") { n }\n public Use(n : int) : int { def r = Low(n); fact { r <= 10 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().Use(40)) } }\n', ['the fact']),
    ('object-no-mutparam', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n Low(mutable n : int) : int ensures value == n { n = 3; n }\n public Use() : int { def r = Low(9); fact { r == 9 } r }\n}\n\nmodule M { Main() : void { WriteLine(A().Use()) } }\n', ['the fact']),
    ('object-no-call', 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing System.Console;\npublic class A {\n public mutable b : int; mutable c : int;\n public F() : void { fact { Z() > 1 } }\n Z() : int { 4 }\n}\n\nmodule M { Main() : void { WriteLine(1) } }\n', ['the fact']),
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
    ('object-no-property-other-input', 'F(x : int, y : int) : int { mutable r = x; when (y != 5) throw System.Exception(); r }\nproperty { F(x, y) <= 5 }\nSystem.Console.WriteLine(F(1, 5));\n', ['main.n:2:', 'x = 6']),
    # fact in a file: about its variables
    ('file-fact', 'mutable total : int = 5;\nmutable cap : int = 10;\nfact { total <= cap }\nAdd(n : int) : void { when (n >= 0 && n <= cap - total) total = total + n }\n'
     'Run() : void { Add(3); System.Console.WriteLine(if (total == 8) "ran" else "no") }\nRun();\n', None),
    ('file-fact-false', 'mutable total : int = 5;\nfact { total >= 0 }\nAdd(n : int) : void {\n  total = n\n}\n' + RUN, ['main.n:4:', 'may break the fact']),
    ('file-fact-start', 'mutable total : int = 0 - 5;\nfact { total >= 0 }\n' + RUN, ['may break the fact']),
    ('file-fact-top-level', 'mutable total : int = 5;\nfact { total >= 0 }\nLook() : void { System.Console.WriteLine(total) }\ntotal = 0 - 1;\nLook();\ntotal = 2;\n' + RUN, ['main.n:4:', 'may break the fact']),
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
check('class-report', code == 0 and '1 fact(s)' in out, out)

# (the whole program unchecked)
d, code, out = build('no-unchecked-program', 'W(n : int) : int { n + 1 }\nproperty { W(x) > x }\n' + RUN, '-checked-')
check('no-unchecked-program', code != 0 and 'x = 2147483647' in out, out)
d, code, out = build('no-unchecked-ensures', 'using Nemerle.Imperative;\nusing Nemerle.Assertions;\nW(n : int) : int ensures value > n { unchecked { n + 1 } }\n' + RUN,
                     '-prove:' + str(work / 'unchecked-out'))
check('no-unchecked-ensures', code != 0 and 'is not proved' in out, out)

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
