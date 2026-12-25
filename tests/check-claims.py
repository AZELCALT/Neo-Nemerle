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
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-claims-'))
print('Claim checks:', work, flush=True)
failed = []

SUM = 'Sum(n : int) : int { if (n <= 0) 0 else n + Sum(n - 1) }\n'
DOUBLE = 'Double(x : int) : int { x + x }\nHalf(x : int) : int { x / 2 }\n'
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
    ('no-effects', 'public mutable c : int = 0;\nNext() : int { c = c + 1; c }\nproperty { Next() == Next() }\n' + RUN, ['main.n:3:', 'cannot look into']),
    ('no-class-fact-yet', 'public class A { public mutable B : int; fact { B >= 0 } }\n' + RUN, ['whole class or file is not supported yet']),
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


# (each case is a compile of its own: several at once, reported in order)
with concurrent.futures.ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
    results = list(pool.map(attempt, CASES))
for (name, source, expected), (code, out, ran) in zip(CASES, results):
    if expected == 'any':
        check(name, code in (0, 1) and 'nhandled' not in out, out)
    elif expected is None:
        check(name, code == 0 and ran.returncode == 0 and ran.stdout.strip() == 'ran', out + (ran.stdout + ran.stderr if ran else ''))
    else:
        check(name, code != 0 and all(e in out for e in expected), out)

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
