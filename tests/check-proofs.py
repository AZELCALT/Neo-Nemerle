#!/usr/bin/env python3
"""Contract proofs with `ncc -prove:DIR'. Each sample proves with the compiler's own solver; a broken variant is refused
with exactly the errors it deserves; proved libraries say in their DLL what callers may rely on, pinned by digest. With --lean, Lean checks the same proof.lean files independently and must agree."""

import argparse
import concurrent.futures
import os
import pathlib
import re
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--lean', help='a Lean 4 executable: cross-check every proof.lean (optional)')
a = p.parse_args()
tc = a.toolchain.resolve()
repo = pathlib.Path(__file__).resolve().parents[1]
samples = repo / 'samples'
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-proofs-'))
print('Proof checks:', work, flush=True)
failures = []


def ncc(name, sources, *extra):
    out = work / name
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), *map(str, sources), '-target:library', '-out:' + str(out) + '.dll',
                        '-launcher-', '-target-references:' + str(tc / 'references'), '-no-color', '-prove:' + str(out), *extra],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return r.returncode, r.stdout, out


def lean(directory):
    """The obligations Lean rejects in directory/proof.lean (by namespace.theorem), or None without --lean."""
    if not a.lean:
        return None
    path = directory / 'proof.lean'
    r = subprocess.run([a.lean, str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = path.read_text(encoding='utf-8').split('\n')
    rejected = set()
    for m in re.finditer(r':(\d+):\d+: error', r.stdout):
        for i in range(int(m.group(1)) - 1, -1, -1):
            if lines[i].startswith('theorem '):
                ns = next(l.split()[1] for l in reversed(lines[:i]) if l.startswith('namespace '))
                rejected.add(ns + '.' + lines[i].split()[1])
                break
    if r.returncode != 0 and not rejected:
        rejected.add('(lean failed: ' + r.stdout.strip()[-300:] + ')')
    return rejected


def check(name, ok, detail=''):
    print(('PASS: ' if ok else 'FAIL: ') + name + ('' if ok else '\n' + detail), flush=True)
    if not ok:
        failures.append(name)


def each(rows):
    """Runs the function below once for each row, a few at a time (each compiles a program of its own)."""
    def run(case):
        with concurrent.futures.ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
            list(pool.map(case, rows))
    return run


def report(directory):
    path = directory / 'proof.txt'
    return path.read_text(encoding='utf-8') if path.exists() else ''


def refused(name, text, errors, *extra):
    """The program is refused with these errors and no others (each a part of its message); Lean accepts the rest."""
    source = work / (name + '.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name, [source], *extra)
    told = [line for line in out.splitlines() if ': error: ' in line]
    left = list(told)
    missing = []
    for error in errors:
        found = next((line for line in left if error in line), None)
        if found: left.remove(found)
        else: missing.append(error)
    words = report(directory)
    rejected = lean(directory) if words else None
    check(f'{name}: refused' + (', Lean accepts what is proved' if rejected == set() else ''),
          code != 0 and not missing and not left and 'NOT PROVED' in words and not rejected,
          out[-2500:] + f'\nmissing: {missing}\nnot expected: {left}\nLean rejects: {rejected}')


# samples that prove, and how many obligations each has
PROVED = [('scalar_proof', 2), ('call_proof', 4), ('field_proof', 6), ('counter_call_proof', 9),
          ('counter_sequence_proof', 22), ('counter_branch_proof', 11), ('counter_loop_proof', 38),
          ('counter_exit_proof', 57), ('array_search_proof', 15), ('array_write_proof', 11), ('subtype_proof', 6)]
@each(PROVED)
def case(row):
    name, count = row
    code, out, directory = ncc(name, [samples / (name + '.n')])
    ok = code == 0 and f'all {count} obligations proved' in out
    words = report(directory)
    ok = ok and 'Suppose the opposite' in words and 'NOT PROVED' not in words
    rejected = lean(directory) if ok else None
    check(f'{name}: {count} obligations proved' + (', Lean agrees' if rejected == set() else ''),
          ok and not rejected, out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))

COPY = '''rule Writer { exclusive; }
rule Reader { shared; }

CopyFirst(dst[Writer] : array[int], src[Reader] : array[int], count : int) : void \\ {State, IO, Throw}
  [requires 0 <= count && count <= dst.Length && count <= src.Length,
   writes dst,
   ensures count == 0 || dst[0] == src[0]]
{
  mutable i = 0;
  while (i < count)
    [invariant 0 <= i && i <= count && (i == 0 || dst[0] == src[0])]
  {
    dst[i] = src[i];
    i = i + 1;
  }
}
'''

# read from the typed program: locals need no annotation, may sit in a branch and may share a name
TYPED = [('typed_locals', '''rule WriteCounter { exclusive; }
sealed class Counter { public mutable Count : int; }
Bump(counter[WriteCounter] : Counter, limit : int, wide : int) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit, writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1]
{
  if (wide > 0) { mutable step = 2; step = step - 1; counter.Count = counter.Count + step; }
  else { mutable step = 1; counter.Count = counter.Count + step; }
}
''', 8),
         # (the ownership checker's fact that a method writes nothing it is given: calls to it keep every field)
         ('ownership_feed', '''rule WriteCounter { exclusive; }
rule ReadCounter { shared; }

sealed class Counter
{
  public mutable Count : int;
}

Report(counter[ReadCounter] : Counter, note : int) : void \\ {IO, State}
{
  System.Console.WriteLine(counter.Count);
  System.Console.WriteLine(note);
}

Bump(counter[WriteCounter] : Counter, spare[ReadCounter] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit,
   writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1 && spare.Count == old(spare.Count)]
{
  Report(spare, spare.Count);
  System.Console.WriteLine(counter.Count);
  counter.Count = counter.Count + 1;
  Report(counter, limit - counter.Count);
}
''', 10),
         # (several arrays: an exclusive one is no other argument's array, so writing it keeps the others)
         ('copy_arrays', COPY, 13),
         ('pick_arrays', '''using Nemerle.Imperative;
rule Reader { shared; }

Pick(a[Reader] : array[int], b[Reader] : array[int], first : int) : int
  [requires a.Length > 0 && b.Length > 0, ensures value == a[0] || value == b[0]]
{
  when (first > 0) return a[0];
  b[0]
}
''', 3)]
# laws of the library's combinators: ForAll and Exists are a fact of every or some element, Map a new array whose every
# element is the function of the matching one (the lambda stays inside the fragment, so it has no effect)
LAWS = '''using Nemerle.Imperative;
using Nemerle.Collections;

Clear(a : array[int]) : void \\ {IO, State, Throw}
  [requires a.Length == 2, writes a, ensures a.:ForAll(x => x == 0)]
{
  a[0] = 0;
  a[1] = 0;
}

FirstOrZero(a : array[int]) : int
  [requires a.Length > 0, ensures value >= 0]
{
  when (a.:Exists(x => x < 0)) return 0;
  a[0]
}

Bumped(a : array[int], i : int) : int
  [requires a.:ForAll(x => x >= -5 && x <= 5) && 0 <= i && i < a.Length,
   ensures value >= 0 && value <= 20]
{
  def b = a.:Map(x => x + 5);
  def c = b.:Map(x => x + x);
  c[i]
}
'''
TYPED += [('law_map', '''using Nemerle.Collections;


Shifted(a : array[int], i : int) : int
  [requires 0 <= i && i < a.Length && a.:ForAll(x => x >= 0 && x < 100),
   ensures value >= 1 && value <= 100]
{
  def b = a.:Map(x => x + 1);
  b[i]
}
''', 4),
          ('law_quantifiers', LAWS, 12)]
# the fragment: products (a constant factor, or two factors with known ranges), arithmetic and array reads in
# `requires' (assumed in the body, shown at each call), a boolean `if' in a combinator's function, and arithmetic on
# the right of `&&'/`||' checked only where it is evaluated
FRAGMENT = '''using Nemerle.Collections;
rule Reader { shared; }

Twice(x : int) : int
  [requires 0 <= x && x <= 1000, ensures value == x * 2]
{ x * 2 }

Area(w : int, h : int) : int
  [requires 0 <= w && w <= 1000 && 0 <= h && h <= 1000, ensures value >= 0 && value <= 1000000]
{ w * h }

Half(x : int, y : int) : int
  [requires 0 <= x && x + y <= 100 && y >= 0, ensures value >= 0]
{ x }

Use(y : int) : int
  [requires 0 <= y && y <= 10, ensures value >= 0]
{ Half(y, y * 2) }

Guarded(x : int, y : int) : int
  [requires 0 <= x && x <= 100, ensures value >= 0]
{ if (x > 50 || y < 2147483000 && x + y > 0) 1 else 0 }

First(a[Reader] : array[int], n : int) : int
  [requires 0 <= n && n + 1 <= a.Length && a[0] > 0, ensures value > 0]
{ a[0] }

Small(a[Reader] : array[int]) : int
  [requires a.Length == 2 && a.:ForAll(x => if (x < 0) false else x < 100), ensures value >= 0 && value < 100]
{ a[1] }

Main() : void { System.Console.WriteLine(Twice(2) + Area(2, 3) + Use(3) + Guarded(1, 2) + First(array[5, 1], 1) + Small(array[1, 2])) }
'''
TYPED += [('fragment', FRAGMENT, 14)]
# (name, source, the obligations that fail)
FRAGMENT_BROKEN = [
    ('product_unbounded', '''Area(w : int, h : int) : int
  [requires 0 <= w && 0 <= h, ensures value >= 0]
{ w * h }
Main() : void { System.Console.WriteLine(Area(20, 30)) }
''', ['cannot prove that the program never stops with an exception here']),
    ('lambda_if_broken', '''using Nemerle.Collections;
rule Reader { shared; }
Small(a[Reader] : array[int]) : int
  [requires a.Length == 2 && a.:ForAll(x => if (x < 0) true else x < 100), ensures value >= 0]
{ a[1] }
Main() : void { System.Console.WriteLine(Small(array[3, 4])) }
''', ["cannot prove that `Small' ensures `value >= 0'"]),
    ('requires_call_broken', '''Half(x : int, y : int) : int
  [requires 0 <= x && x + y <= 100 && y >= 0, ensures value >= 0]
{ x }
UseBad(y : int) : int
  [requires 0 <= y, ensures value >= 0]
{ Half(y, y) }
Main() : void { System.Console.WriteLine(UseBad(3)) }
''', ["cannot prove that `Half' may be called here"]),
]
# the law of Fold: induction over the elements, the invariant taken from the goal (no invariant is written)
FOLD = '''using Nemerle.Collections;

Total(a : array[int]) : int
  [requires a.:ForAll(x => x >= 0 && x <= 100), ensures value >= 0]
{
  a.:Fold(0, (x, acc) => if (acc > 1000000) acc else acc + x)
}

CountBig(a : array[int]) : int
  [ensures value >= 0 && value <= a.Length]
{
  def n = a.:Fold(0, (x, acc) => if (x > 10) acc + 1 else acc);
  n
}
'''
TYPED += [('law_fold', FOLD, 6),
          # declared borrows lent to the library's combinators (a law of the library: they read the array, keep none)
          ('law_borrows', '''using Nemerle.Collections;

rule Reader { shared; }
rule Writer { exclusive; }
rule Owner { owned; }

Positive(a[Reader] : array[int]) : bool { a.:ForAll(x => x > 0) }
Bumped(a[Reader] : array[int]) : array[int] { a.:Map(x => x + 1) }
Sum(a[Writer] : array[int]) : int { a.:Fold(0, (x, acc) => acc + x) }

Shifted(a[Reader] : array[int], i : int) : int
  [requires 0 <= i && i < a.Length && a.:ForAll(x => x >= 0 && x < 100), ensures value >= 1 && value <= 100]
{ def b = a.:Map(x => x + 1); b[i] }

Main() : void
{
  let a[Owner] : array[int] = array[1, 2, 3];
  System.Console.WriteLine($"$(Positive(a)) $(Bumped(a)[0]) $(Sum(a)) $(Shifted(a, 1))");
}
''', 4)]
@each(TYPED)
def case(row):
    name, text, count = row
    source = work / (name + '.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name, [source])
    ok = code == 0 and f'all {count} obligations proved' in out
    rejected = lean(directory) if ok else None
    check(f'{name}: {count} obligations proved' + (', Lean agrees' if rejected == set() else ''),
          ok and not rejected, out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))

# a proved program runs without its postcondition and invariant checks; its precondition check stays
source = work / 'run_proved.n'
source.write_text('''rule Owner { owned; }
rule WriteCounter { exclusive; }

sealed class Counter
{
  public mutable Count : int;
}

Fill(counter[WriteCounter] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires 0 <= counter.Count && counter.Count <= limit, writes counter.Count, ensures counter.Count == limit]
{
  while (counter.Count < limit)
    [invariant 0 <= counter.Count && counter.Count <= limit]
  {
    counter.Count = counter.Count + 1;
  }
}

Run() : void
{
  let c[Owner] : Counter = Counter();
  Fill(c, 5);
  System.Console.WriteLine(c.Count);
  try { Fill(c, 2) } catch { | e is System.Exception => System.Console.WriteLine(e.GetType().Name) }
}

Run();
''', encoding='utf-8')
out_dll = work / 'run_proved.dll'
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(out_dll), '-launcher-',
                    '-target-references:' + str(tc / 'references'), '-no-color', '-prove:' + str(work / 'run_proved')],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
shutil.copy(tc / 'Nemerle.dll', work)
ran = subprocess.run(['dotnet', str(out_dll)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) if r.returncode == 0 else None
binary = out_dll.read_bytes() if out_dll.exists() else b''
check('proved checks are left out of the code, the precondition check stays',
      ran is not None and ran.stdout.split() == ['5', 'AssertionException'] and '2 proved runtime check(s) left out' in r.stdout
      and binary.count('Ensures'.encode('utf-16-le')) == 0 and binary.count('loop invariant'.encode('utf-16-le')) == 0
      and binary.count('Requires'.encode('utf-16-le')) == 1,
      r.stdout[-2000:] + ('' if ran is None else ran.stdout[-500:]))

# effects follow the proof: a proved check left out of the code has none, and a fully proved caller counts a call
# with the precondition it establishes (so `Bump' needs neither IO nor Throw); a broken guard brings them back
FREE = '''class PercentStep
{
  public static Tick(x : int) : int \\ {IO, Throw}
    [requires 0 <= x && x < 100, ensures value == old(x) + 1]
  {
    x + 1
  }

  public static Clamp(x : int) : int \\ {}
    [ensures 0 <= value && value <= 100]
  {
    if (x < 0) 0 else if (x > 100) 100 else x
  }

  public static Bump(x : int) : int \\ {}
    [ensures 0 <= value && value <= 100]
  {
    if (0 <= x && x < 100) Tick(x) else if (x < 0) 0 else 100
  }
}
'''
for name, text, ok_expected in [('throw_free', FREE, True),
                                ('throw_broken', FREE.replace('if (0 <= x && x < 100) Tick(x)', 'if (x < 100) Tick(x)'), False)]:
    source = work / (name + '.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name, [source])
    if ok_expected:
        check('a proved method needs no effects for checks that cannot fail',
              code == 0 and 'counted as its proof leaves them' in out, out[-2000:])
    else:
        check('an unproved precondition keeps the callee check\'s effects',
              code != 0 and "does not match inferred {IO, Throw} for `Bump'" in out, out[-2000:])

# a shared array is not written (the ownership checker refuses it), so the proof may keep it as it was
source = work / 'copy_shared.n'
source.write_text(COPY.replace('   writes dst,', '   writes dst,\n   writes src,').replace('    dst[i] = src[i];', '    dst[i] = src[i];\n    src[i] = 0;'),
                  encoding='utf-8')
code, out, directory = ncc('copy_shared', [source])
check('writing a shared array is refused', code != 0 and 'a shared borrow is read-only' in out, out[-2000:])

# placeholders: a reference parameter without an ownership mode is exclusive when written and shared when not, and the
# evidence of every call must show it is no other argument's object (a new object made after the other value was bound
# is not that value; a pair of the caller's own parameters is owed by the caller's calls)
PLAIN = COPY.replace('rule Writer { exclusive; }\nrule Reader { shared; }\n\n', '').replace('dst[Writer]', 'dst').replace('src[Reader]', 'src') \
    .replace('dst[i] = src[i]', 'dst[i] = -1').replace('dst[0] == src[0]', 'src[0] >= 0').replace('requires 0 <= count', 'requires src.Length > 0 && src[0] >= 0 && 0 <= count')
CALLS = {
    'placeholder_private': ('private ', """
Backup(source : array[int]) : array[int]
{
  def copy = array(source.Length);
  CopyFirst(copy, source, source.Length);
  copy
}

Run() : void
{
  def b = Backup(array[1, 2, 3]);
  def c = array(3);
  CopyFirst(c, b, 3);
  System.Console.WriteLine(c[2]);
}
Run();
"""),
    'placeholder_public': ('', "\nRun() : void { def a = array[1, 2]; def b = array(2); CopyFirst(b, a, 2) }\nRun();\n"),
    'placeholder_same': ('private ', "\nRun() : void { def a = array[1, 2]; def b = a; CopyFirst(a, b, 2) }\nRun();\n"),
    'placeholder_mutable': ('private ', "\nRun() : void { def a = array[1, 2]; mutable m = array(2); m = a; CopyFirst(a, m, 2) }\nRun();\n"),
    'placeholder_returned': ('private ', "\nSame(x : array[int]) : array[int] { x }\nRun() : void { def c = array(2); def b = Same(c); CopyFirst(b, c, 2) }\nRun();\n"),
    'placeholder_owed': ('private ', "\nprivate Mirror(t : array[int], s : array[int]) : void { CopyFirst(t, s, 0) }\nRun() : void { def a = array[1, 2]; Mirror(a, a) }\nRun();\n"),
    'placeholder_value': ('private ', "\nRun() : void { def a = array[1, 2]; def f = CopyFirst; f(a, a, 2) }\nRun();\n"),
    # (side metadata: what each method's result may be, so a call's result is followed through its callee)
    'summary_fresh': ('private ', """
Make(n : int) : array[int] { array(n) }
Backup(source : array[int]) : array[int] { def copy = Make(source.Length); CopyFirst(copy, source, source.Length); copy }
Run() : void { def a = array[1, 2, 3]; def b = Backup(a); CopyFirst(b, a, 3); CopyFirst(a, Backup(b), 3) }
Run();
"""),
    'summary_same': ('private ', "\nSame(x : array[int]) : array[int] { x }\nTwice(x : array[int]) : array[int] { Same(Same(x)) }\n"
                     "Run() : void { def c = array(3); def b = Twice(c); CopyFirst(b, c, 3) }\nRun();\n"),
    'summary_branch': ('private ', "\nPick(x : array[int], fresh : bool) : array[int] { if (fresh) array(x.Length) else x }\n"
                       "Run() : void { def c = array(3); def b = Pick(c, System.DateTime.Now.Year > 3000); CopyFirst(b, c, 3) }\nRun();\n"),
    'summary_virtual': ('private ', "\nclass Source { public virtual Get(x : array[int]) : array[int] { array(x.Length) } }\n"
                        "class Tricky : Source { public override Get(x : array[int]) : array[int] { x } }\n"
                        "Run() : void { def c = array(3); def s : Source = Tricky(); def b = s.Get(c); CopyFirst(b, c, 3) }\nRun();\n"),
}
EXPECT = {
    'placeholder_private': (True, 'an object made after the other value was bound is not that value'),
    'placeholder_public': (None, "there the separation is owed like a precondition, so the method's checks stay in the code"),
    'placeholder_same': (False, 'they are the same object'),
    'placeholder_mutable': (False, 'nothing shows they differ'),
    'placeholder_returned': (False, 'they are the same object'),
    'placeholder_owed': (False, 'they are the same object'),
    'placeholder_value': (None, 'is also used as a function value'),
    'summary_fresh': (True, 'inside the call at'),
    'summary_same': (False, 'they are the same object'),
    'summary_branch': (False, 'they are the same object'),
    'summary_virtual': (False, 'nothing shows they differ'),
}
@each(CALLS.items())
def case(row):
    name, (modifier, calls) = row
    source = work / (name + '.n')
    source.write_text(PLAIN.replace('CopyFirst(dst', modifier + 'CopyFirst(dst', 1) + calls, encoding='utf-8')
    out_dll = work / (name + '.dll')
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(out_dll), '-launcher-',
                        '-target-references:' + str(tc / 'references'), '-no-color', '-prove:' + str(work / name)],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    words = report(work / name)
    # (proved; proved, but the checks stay for callers that are not seen; or refused, and the error names the call)
    proved, reason = EXPECT[name]
    if proved is False:
        ok = r.returncode != 0 and 'if every call gave different objects' in r.stdout and reason in r.stdout
    else:
        ok = r.returncode == 0 and reason in words and 'It holds as long as' in words and ('left out' in r.stdout) == (proved is True)
    rejected = lean(work / name) if ok else None
    check(f'{name}: ' + ('refused' if proved is False else 'proved') + ' from the evidence of the calls'
          + (', Lean agrees' if rejected == set() else ''), ok and not rejected, r.stdout[-2000:] + '\n' + words[-1500:])

# what a callee without a contract writes is known to its caller
refused('writer_feed', '''rule WriteCounter { exclusive; }

sealed class Counter
{
  public mutable Count : int;
}

Clear(counter[WriteCounter] : Counter) : void \\ State
{
  counter.Count = 0;
}

Bump(counter[WriteCounter] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit,
   writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1]
{
  counter.Count = counter.Count + 1;
  Clear(counter);
}
''', ["cannot prove that `Bump' ensures `counter.Count == old(counter.Count) + 1'"])

# broken variants: (name, sample, change, the errors)
BROKEN = [
    ('scalar_guard', 'scalar_proof', ('if (x < 100) x + 1 else x', 'if (x <= 100) x + 1 else x'),
     ["cannot prove that `Bump' ensures `0 <= value && value <= 100 && value >= old(x)': it is false for x = 100"]),
    ('call_guard', 'call_proof', ('if (x < 100) Tick(x) else x', 'if (x <= 100) Tick(x) else x'),
     ["cannot prove that `Tick' may be called here: it requires `0 <= x && x < 100': it is false for x = 100"]),
    ('call_body', 'call_proof', ('  {\n    x + 1\n  }', '  {\n    x\n  }'),
     ["cannot prove that `Tick' ensures `value == old(x) + 1': it is false for x = 0"]),
    ('array_alias', 'array_write_proof', ('&& index != other,', ','), ["cannot prove that `SetAt' ensures"]),
    ('array_bound', 'array_write_proof', ('index < values.Length && 0', 'index <= values.Length && 0'),
     ['cannot prove that the program never stops with an exception here: it is false for values = 1, index = 1']),
]
@each(BROKEN)
def case(row):
    name, sample, (old, new), errors = row
    text = (samples / (sample + '.n')).read_text(encoding='utf-8')
    assert old in text, name
    refused(name, text.replace(old, new, 1), errors)

each(FRAGMENT_BROKEN)(lambda row: refused(*row))
# a condition on every element that one element breaks
refused('law_broken', LAWS.replace('  a[1] = 0;', '  a[1] = 1;'), ["cannot prove that `Clear' ensures `a.ForAll(x => x == 0)'"])
# a fold whose goal does not follow: the step cannot keep `value < a.Length'
refused('fold_broken', FOLD.replace('value <= a.Length', 'value < a.Length'), ["cannot prove that `CountBig' ensures `value >= 0 && value < a.Length'"])

# contracts across files, and verified libraries pinned by digest
modules = samples / 'proof_modules'
code, out, directory = ncc('modules', [modules / 'proof_tick.n', modules / 'proof_bump.n'])
check('two files: a call proved from its callee\'s contract', code == 0 and 'all 15 obligations proved' in out, out[-2000:])


def library(name, source):
    code, out, directory = ncc(name, [source], '-prove-library')
    pin = re.search(r'Verified library pin (\S.*\.dll=[0-9a-f]{64})', out)
    check(f'{name}: proved and pinned', code == 0 and pin is not None, out[-2000:])
    return pin.group(1) if pin else ''


tick = library('proof_tick', modules / 'proof_tick.n')
code, out, directory = ncc('proof_bump', [modules / 'proof_bump.n'], '-verified-library:' + tick)
words = report(directory)
check('a caller uses the pinned summary, and the library says its method ends',
      code == 0 and "what `Tick' requires" in words and 'CounterOps.Tick, which ends' in words
      and "Uses proof_tick.CounterOps.Tick's contract, proved in the pinned library proof_tick" in words, out[-2000:] + words[-2000:])
wrong = tick.rsplit('=', 1)[0] + '=' + '0' * 64
code, out, directory = ncc('proof_bump_wrong', [modules / 'proof_bump.n'], '-verified-library:' + wrong)
check('a wrong pin is refused', code != 0 and 'verified library digest mismatch' in out, out[-2000:])
arrays = library('proof_array', modules / 'proof_array.n')
code, out, directory = ncc('proof_array_caller', [modules / 'proof_array_caller.n'], '-verified-library:' + arrays)
words = report(directory)
check('a caller replays a library\'s array updates', code == 0 and "Replace's contract, proved in the pinned library proof_array" in words, out[-2000:])

# a verified library also says which of its methods change nothing, and each proved method's effects when its
# precondition holds: a caller in another assembly keeps its fields across the one and needs no Throw for the other
HELPERS = '''public rule Writer { exclusive; }
public rule Reader { shared; }

public sealed class Counter
{
  public mutable Count : int;
}

public Report(counter[Reader] : Counter, note : int) : void \\ {IO, State}
{
  System.Console.WriteLine(counter.Count);
  System.Console.WriteLine(note);
}

public Step(counter[Writer] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit, writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1]
{
  counter.Count = counter.Count + 1;
}
'''
source = work / 'helpers.n'
source.write_text(HELPERS, encoding='utf-8')
helpers = library('helpers', source)
source = work / 'helpers_user.n'
source.write_text('''using helpers;

Bump(counter[Writer] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit, writes counter.Count,
   ensures counter.Count == old(counter.Count) + 1]
{
  Report(counter, limit);
  Step(counter, limit);
  Report(counter, 0);
}

Twice(counter[Writer] : Counter, room : int, limit : int) : void \\ State
  [writes counter.Count, ensures counter.Count >= old(counter.Count)]
{
  when (counter.Count >= 0 && counter.Count < room && room < limit)
  {
    Step(counter, limit);
    Step(counter, limit);
  }
}
''', encoding='utf-8')
code, out, directory = ncc('helpers_user', [source], '-verified-library:' + helpers)
words = report(directory)
rejected = lean(directory) if code == 0 else None
check('a library\'s unchanging methods and guarded effects reach callers in other assemblies'
      + (', Lean agrees' if rejected == set() else ''),
      code == 0 and "Step's contract, proved in the pinned library helpers" in words and "the effects of `Twice' are counted" in out
      and not rejected, out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))

# termination: loops end when a distance in their condition goes down on every pass; calls of a method to itself, or
# around a cycle of methods, end when a parameter position goes down (never up) around every cycle; callees must end
source = work / 'ending.n'
source.write_text('''rule WriteCounter { exclusive; }

sealed class Counter
{
  public mutable Count : int;
}

Spin(counter[WriteCounter] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires 0 <= counter.Count && counter.Count <= limit, writes counter.Count, ensures counter.Count == limit]
{
  while (counter.Count < limit)
    [invariant 0 <= counter.Count && counter.Count <= limit]
  {
    counter.Count = counter.Count;
  }
}

CountDown(n : int, acc : int) : int
  [requires n >= 0 && n <= 1000 && acc >= 0 && acc + n <= 2000, ensures value == acc + n]
{
  if (n == 0) acc else CountDown(n - 1, acc + 1)
}

Forever(n : int) : int
  [requires n >= 0 && n <= 10, ensures value >= 0]
{
  if (n == 0) 0 else Forever(n)
}

UsesCount(n : int) : int
  [requires n >= 0 && n <= 1000, ensures value == n]
{
  CountDown(n, 0)
}

Even(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= 0]
{
  if (n == 0) 1 else Odd(n - 1)
}

Odd(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= 0]
{
  if (n == 0) 0 else Even(n - 1)
}

UsesEven(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= 0]
{
  Even(n)
}

Ping(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= 0]
{
  if (n == 0) 0 else Pong(n)
}

Pong(n : int) : int
  [requires n >= 1 && n <= 100, ensures value >= 0]
{
  Ping(n - 1)
}
''', encoding='utf-8')
code, out, directory = ncc('ending', [source])
words = report(directory)
ends = dict(re.findall(r'^ending\.(\w+) \(.*\n(?:  .*\n|Lean.*\n)*?  Terminates: (yes|not shown)', words, re.M))
check('termination: loop distances, recursion, cycles and callees (' + ', '.join(f'{k} {v}' for k, v in sorted(ends.items())) + ')',
      code == 0 and ends == {'Spin': 'not shown', 'CountDown': 'yes', 'Forever': 'not shown', 'UsesCount': 'yes', 'Even': 'yes',
                             'Odd': 'yes', 'UsesEven': 'yes', 'Ping': 'yes', 'Pong': 'yes'}
      and 'the loop at line 11 is not shown to end' in words, out[-2000:] + '\n' + words[-3000:])

# loops without a written invariant: the prover infers one (bounds, start values, the goal over the part done, what is
# written at a counter, what made no earlier pass leave), keeping only candidates that hold on entry and through a pass
source = work / 'inferred.n'
source.write_text('''using Nemerle.Imperative;
using Nemerle.Collections;
rule WriteCounter { exclusive; }
rule ReadArray { shared; }
rule WriteArray { exclusive; }

sealed class Counter
{
  public mutable Count : int;
}

Fill(counter[WriteCounter] : Counter, limit : int) : void \\ {IO, State, Throw}
  [requires 0 <= counter.Count && counter.Count <= limit, writes counter.Count, ensures counter.Count == limit]
{
  while (counter.Count < limit)
    counter.Count = counter.Count + 1;
}

Find(values[ReadArray] : array[int], key : int) : int
  [ensures 0 <= value && value <= values.Length
     && (value == values.Length || values[value] == key)
     && Nemerle.Assertions.NoMatchBefore(values, key, value)]
{
  mutable index : int = 0;
  while (index < values.Length)
  {
    when (values[index] == key) return index;
    index = index + 1;
  }
  index
}

Clear(values[WriteArray] : array[int]) : void \\ {IO, State, Throw}
  [writes values, ensures values.:ForAll(x => x == 0)]
{
  mutable i = 0;
  while (i < values.Length)
  {
    values[i] = 0;
    i = i + 1;
  }
}

ClearFor(values[WriteArray] : array[int]) : void \\ {IO, State, Throw}
  [writes values, ensures values.:ForAll(x => x == 0)]
{
  for (mutable i = 0; i < values.Length; i = i + 1)
    values[i] = 0;
}

Double(values[WriteArray] : array[int]) : void \\ {IO, State, Throw}
  [requires values.:ForAll(x => x >= 0 && x <= 1000), writes values, ensures values.:ForAll(x => x >= 0 && x <= 2000)]
{
  for (mutable i = 0; i < values.Length; i = i + 1)
    values[i] = values[i] * 2;
}
''', encoding='utf-8')
code, out, directory = ncc('inferred', [source])
words = report(directory)
rejected = lean(directory) if code == 0 else None
check('loops without a written invariant prove from inferred ones' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'obligations proved' in out and 'NOT PROVED' not in words and not rejected,
      out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))

# sequences: a list[int] is a length and its elements; `[]' or a head and a tail one shorter; value calls anywhere in an
# expression; recursion on the tail ends because the length goes down. Variants: which option, and its integer fields.
DATA = [
        ('sequences', '''using Nemerle.Imperative;

Count(xs : list[int]) : int
  [ensures value == xs.Length]
{
  match (xs)
  {
    | [] => 0
    | _ :: rest => 1 + Count(rest)
  }
}

FirstOr(xs : list[int], fallback : int) : int
  [requires xs.ForAll(x => x >= 0) && fallback >= 0, ensures value >= 0]
{
  match (xs)
  {
    | [] => fallback
    | h :: _ => h
  }
}

Sum(xs : list[int]) : int
  [requires xs.ForAll(x => x >= 0 && x <= 100) && xs.Length <= 1000, ensures value >= 0 && value <= 100 * xs.Length]
{
  match (xs)
  {
    | [] => 0
    | h :: rest => h + Sum(rest)
  }
}
''', 9, []),
        ('variants', '''using Nemerle.Imperative;

variant Shape
{
  | Circle { r : int }
  | Rect { w : int; h : int }
  | Dot
}

Width(s : Shape) : int
  [requires match (s) { | Circle(r) => r >= 0 && r <= 1000 | Rect(w, _) => w >= 0 && w <= 1000 | _ => true },
   ensures value >= 0 && value <= 2000]
{
  match (s)
  {
    | Circle(r) => 2 * r
    | Rect(w, _) => w
    | Dot => 0
  }
}

Twice(s : Shape) : int
  [requires match (s) { | Circle(r) => r >= 0 && r <= 1000 | Rect(w, _) => w >= 0 && w <= 1000 | _ => true },
   ensures value >= 0 && value <= 4000]
{
  Width(s) + Width(s)
}

Kind(s : Shape) : int
  [ensures value >= 1 && value <= 3]
{
  match (s)
  {
    | Circle => 1
    | Rect => 2
    | _ => 3
  }
}
''', 8, ['it calls variants_proofs.Width, which ends'])]


@each(DATA)
def case(row):
    name, text, count, needles = row
    source = work / (name + '_proofs.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name + '_proofs', [source])
    words = report(directory)
    rejected = lean(directory) if code == 0 else None
    check(f'{name}: all {count} obligations proved' + (', Lean agrees' if rejected == set() else ''),
          code == 0 and f'all {count} obligations proved' in out and all(n in words for n in needles) and not rejected,
          out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else '') + '\n' + words[-1500:])

# exceptions and handlers: a throw ends its path (and the report says whether one can run); a catch starts from what
# the try may have left; a finally runs on every exit; a perform is answered by a handler in the method, or by any value
source = work / 'exceptions.n'
source.write_text('''using Nemerle.Imperative;

rule WriteCounter { exclusive; }

sealed class Counter
{
  public mutable Count : int;
}

effect Ask
{
  ask() : int;
}

Checked(n : int) : int
  [requires n >= -100 && n <= 100, ensures value >= 0 && value <= 100]
{
  if (n < 0) throw System.ArgumentException("negative") else n
}

Never(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= 0]
{
  if (n < 0) throw System.ArgumentException("negative") else n
}

Guarded(counter[WriteCounter] : Counter) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < 1000, writes counter.Count, ensures counter.Count >= 0]
{
  try
  {
    counter.Count = counter.Count + 1;
  }
  catch
  {
    | _ is System.Exception => counter.Count = 0
  }
}

Cleanup(counter[WriteCounter] : Counter) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < 1000, writes counter.Count, ensures counter.Count == 7]
{
  try
  {
    counter.Count = counter.Count + 1;
  }
  finally
  {
    counter.Count = 7;
  }
}

Answered(n : int) : int
  [requires n >= 0 && n <= 100, ensures value == n + 5]
{
  handle { def k = perform Ask.ask(); n + k } with { Ask.ask(resume) => resume(5) }
}

Aborted(n : int) : int
  [requires n >= 0 && n <= 100, ensures value == 0]
{
  handle { def k = perform Ask.ask(); n + k } with { Ask.ask(resume) => 0 }
}

Unknown(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= -2147483648]
{
  def k = perform Ask.ask();
  if (k > 0 && k < 100) n + k else n
}
''', encoding='utf-8')
code, out, directory = ncc('exceptions', [source])
words = report(directory)
rejected = lean(directory) if code == 0 else None
check('exceptions and handlers: all 14 obligations proved' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'all 14 obligations proved' in out and not rejected,
      out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))
refused('exceptions_broken', '''using Nemerle.Imperative;
rule WriteCounter { exclusive; }
sealed class Counter { public mutable Count : int; }
effect Ask { ask() : int; }

CatchKeeps(counter[WriteCounter] : Counter) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < 1000, writes counter.Count, ensures counter.Count >= 1]
{
  try { counter.Count = counter.Count + 1; }
  catch { | _ is System.Exception => () }
}

FinallyForgets(counter[WriteCounter] : Counter) : void \\ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < 1000, writes counter.Count, ensures counter.Count == 7]
{
  try { counter.Count = 7; }
  finally { counter.Count = counter.Count + 1; }
}

WrongAnswer(n : int) : int
  [requires n >= 0 && n <= 100, ensures value == n + 5]
{
  handle { def k = perform Ask.ask(); n + k } with { Ask.ask(resume) => resume(6) }
}

UnknownAnswer(n : int) : int
  [requires n >= 0 && n <= 100, ensures value >= n]
{
  def k = perform Ask.ask();
  n + k
}
''', ["cannot prove that `CatchKeeps' ensures `counter.Count >= 1': it could not rule out Count = 0",
     'cannot prove that the program never stops with an exception here: it could not rule out Count = 2147483647',
     "cannot prove that `FinallyForgets' ensures `counter.Count == 7'",
     "cannot prove that `WrongAnswer' ensures `value == n + 5'",
     'cannot prove that the program never stops with an exception here: it could not rule out n = ',
     "cannot prove that `UnknownAnswer' ensures `value >= n'"])

# nonlinear arithmetic: unknowns multiplied out (`x*y' is `y*x'), facts multiplied by each other and squares at least 0
# when a proof needs them, and division and remainder by a constant rounded toward zero, as .NET does
source = work / 'nonlinear.n'
source.write_text('''Area(w : int, h : int) : int
  [requires w >= 0 && w <= 1000 && h >= 1 && h <= 1000, ensures value >= w && value <= 1000000]
{
  w * h
}

Commutes(x : int, y : int) : int
  [requires x >= -1000 && x <= 1000 && y >= -1000 && y <= 1000, ensures value == 0]
{
  x * y - y * x
}

Square(x : int) : int
  [requires x >= -40000 && x <= 40000, ensures value >= 0]
{
  x * x
}

Grows(x : int, y : int) : int
  [requires x >= 3 && x <= 1000 && y >= x && y <= 1000, ensures value >= 9]
{
  x * y
}

Expand(a : int, b : int) : int
  [requires a >= -1000 && a <= 1000 && b >= -1000 && b <= 1000, ensures value == a * a + 2 * a * b + b * b]
{
  (a + b) * (a + b)
}

Half(n : int) : int
  [requires n >= 0 && n <= 1000, ensures value * 2 <= n && n <= value * 2 + 1]
{
  n / 2
}

Digit(n : int) : int
  [requires n >= -1000 && n <= 1000, ensures value > -10 && value < 10]
{
  n % 10
}

Mean(a : int, b : int) : int
  [requires a >= 0 && a <= 1000 && b >= a && b <= 1000, ensures value >= a && value <= b]
{
  (a + b) / 2
}
''', encoding='utf-8')
code, out, directory = ncc('nonlinear', [source])
rejected = lean(directory) if code == 0 else None
check('nonlinear arithmetic: all 21 obligations proved' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'all 21 obligations proved' in out and not rejected,
      out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))
refused('nonlinear_broken', '''BadSquare(x : int) : int
  [requires x >= -40000 && x <= 40000, ensures value > 0]
{
  x * x
}

BadGrows(x : int, y : int) : int
  [requires x >= 3 && x <= 1000 && y >= x && y <= 1000, ensures value >= 10]
{
  x * y
}

BadHalf(n : int) : int
  [requires n >= -1000 && n <= 1000, ensures value * 2 <= n]
{
  n / 2
}

BadDigit(n : int) : int
  [requires n >= -1000 && n <= 1000, ensures value >= 0]
{
  n % 10
}

Overflow(x : int, y : int) : int
  [requires x >= 0 && y >= 0 && x <= 100000 && y <= 100000, ensures value >= 0]
{
  x * y
}
''', ["`BadSquare' ensures `value > 0'", "`BadGrows' ensures `value >= 10'", "`BadHalf' ensures `value * 2 <= n': it is false for n = -1",
     "`BadDigit' ensures `value >= 0'", 'cannot prove that the program never stops with an exception here'])

# whether a method ends, one by one: loops up and down by a varying step, recursion on a list, a number and in pairs
ENDS = r'''using Nemerle.Imperative;
module E {
public Up(n : int) : int [requires n >= 0, ensures value == n] { mutable i = 0; while (i < n) { i = i + 1 } i }
public Spin(n : int) : int [requires n >= 0, ensures value >= 0] { mutable i = 0; while (i < n) { i = i + 0 } i }
public Meet(n : int) : int [requires n >= 0 && n < 1000, ensures value >= 0] { mutable lo = 0; mutable hi = n; while (lo < hi) { if (hi % 2 == 0) lo = lo + 1 else hi = hi - 1 } lo }
public Halve(n : int) : int [requires n >= 0, ensures value >= 0] { mutable k = n; while (k > 0) { k = k / 2 } k }
public Turn(n : int) : int [requires n >= 0 && n < 100, ensures value >= 0] { mutable i = 0; mutable up = true; while (i < n) { if (up) i = i + 1 else i = i - 1; when (i == 5) up = !up; when (i < 0) return 0 } 1 }
public Down(n : int) : int [requires n >= 0, ensures value == 0] { if (n == 0) 0 else Down(n - 1) }
public Same(n : int) : int [requires n >= 0, ensures value == 0] { if (n == 0) 0 else Same(n) }
public Ping(n : int) : int [requires n >= 0, ensures value == 0] { if (n == 0) 0 else Pong(n) }
public Pong(n : int) : int [requires n >= 1, ensures value == 0] { Ping(n - 1) }
public Pang(n : int) : int [requires n >= 0, ensures value == 0] { if (n == 0) 0 else Peng(n) }
public Peng(n : int) : int [requires n >= 0, ensures value == 0] { Pang(n) }
public Walk(xs : list[int]) : int [ensures value >= 0] { mutable left = xs; while (left is _ :: _) { match (left) { | _ :: t => left = t | _ => () } } 0 }
public Len(xs : list[int]) : int [ensures value == xs.Length] { match (xs) { | [] => 0 | _ :: r => 1 + Len(r) } }
public Nest(n : int) : int [requires n >= 0 && n < 100, ensures value >= 0] { mutable i = 0; while (i < n) { mutable j = n; while (j > i) { j = j - 1 } i = i + 1 } i }
public NestBad(n : int) : int [requires n >= 0 && n < 100, ensures value >= 0] { mutable i = 0; while (i < n) { mutable j = 0; while (j < n) { j = 0 } i = i + 1 } i }
Plain(n : int) : int { mutable i = 0; while (i < n) { i = i + 1 } i }
public CallsPlain(n : int) : int [requires n >= 0, ensures value >= 0] { def r = Plain(n); if (r < 0) 0 else r }
public CallsUp(n : int) : int [requires n >= 0, ensures value == n] { Up(n) }
public Given(f : int -> int) : int [ensures value >= 0] { def r = f(1); if (r < 0) 0 else r }
public Handed(xs : list[int]) : int [ensures value >= 0] { def go(x : int) : void { when (x > 0) [x].Iter(go) } go(1); 0 }
public Skip(n : int) : int [requires n >= 0 && n < 50, ensures value >= 0] { mutable i = 0; while (i < n) { when (i == 7) { i = i + 2; continue } i = i + 1 } i }
}
'''
source = work / 'ends.n'
source.write_text(ENDS, encoding='utf-8')
code, out, directory = ncc('ends', [source])
words = report(directory)
ends = dict(re.findall(r'^ends\.E\.(\w+) \(.*\n(?:  .*\n|Lean.*\n)*?  Terminates: (yes|not shown)', words, re.M))
endless = {'CallsPlain', 'Spin', 'Turn', 'Same', 'Pang', 'Peng', 'NestBad', 'Given', 'Handed'}
check('termination: ' + ', '.join(sorted(k for k, v in ends.items() if v == 'yes')) + ' end; ' + ', '.join(sorted(endless)) + ' may not',
      code == 0 and len(ends) == 20 and {k for k, v in ends.items() if v != 'yes'} == endless, out[-2000:] + str(ends))

# null: who may pass it to a method that cannot go on with it, through a method that only hands it on
refused('nulls', '''class Box { public mutable N : int; }
module M {
  Inner(b : Box) : int [requires true, ensures value == b.N] { b.N }
  Hand(b : Box) : int [requires true, ensures value == b.N] { Inner(b) }
  Good(n : int) : int [requires true, ensures value == n] { def b = Box(); b.N = n; Hand(b) }
  Bad(n : int) : int [requires true, ensures value >= 0 || value < 0] { def b = if (n > 3) null else Box(); Hand(b) }
  Safe(n : int) : int [requires true, ensures value >= 0 || value < 0] { def b = if (n > 3) null else Box(); if (b == null) 0 else Hand(b) }
}
''', ["`b' may be null in this call of `Hand', which stops with an exception then"])

# an operation's own body only throws until a handler is around it: what comes after it is still looked at
refused('operation', '''effect Ask { ask() : int; }
False() : int [requires true, ensures value == 5] { def k = perform Ask.ask(); if (k == 1) 6 else 5 }
''', ["cannot prove that `False' ensures `value == 5'"])

# a check inside a `try' whose handler goes on is not left out: breaking it is part of what the program does
source = work / 'keep.n'
source.write_text('''using Nemerle.Collections;
class Tool { public static Loop(n : int) : int
  [requires n >= 0, ensures value >= 0]
{
  mutable i = 0;
  try { while (i < n) [invariant i <= 5] { i = i + 1 } } catch { | _ is System.Exception => i = 77 }
  i
}
public static Plain(n : int) : int
  [requires n >= 0 && n < 100, ensures value == n]
{
  mutable i = 0;
  while (i < n) [invariant i <= n] { i = i + 1 }
  i
} }
System.Console.WriteLine(Tool.Loop(9));
System.Console.WriteLine(Tool.Plain(9));
''', encoding='utf-8')
out_dll = work / 'keep.dll'
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(source), '-out:' + str(out_dll), '-launcher-',
                    '-target-references:' + str(tc / 'references'), '-no-color', '-prove:' + str(work / 'keep')],
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
ran = subprocess.run(['dotnet', str(out_dll)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) if r.returncode == 0 else None
check('a check inside a try stays in the code', ran is not None and ran.stdout.split() == ['77', '9'], r.stdout[-2000:] + ('' if ran is None else ran.stdout[-500:]))

# a loop's own rule: it must hold before the loop and after every round, and an array the loop does not write keeps
# its elements only when it is another array for sure
refused('rules', '''rule Alone { exclusive; }
module M {
  Five(n : int) : int [requires n >= 0, ensures value >= 0] { mutable i = 0; while (i < n) [invariant i <= 5] { i = i + 1 } i }
  Late(n : int) : int [requires n >= 0, ensures value >= 0] { mutable i = 1; while (i < n) [invariant i <= n] { i = i + 1 } i }
  Other(a[Alone] : array[int], b : array[int], n : int) : int
    [requires n > 0 && n <= a.Length && b.Length > 0 && b[0] >= 0, writes a, ensures b[0] >= 0]
  { mutable i = 0; while (i < n) [invariant i >= 0 && (i == 0 || b[0] >= 0)] { a[i] = -1; i = i + 1 } i }
  Same(a : array[int], n : int) : int
    [requires n > 0 && n <= a.Length && a[0] >= 0, writes a, ensures value >= 0]
  { mutable i = 0; while (i < n) [invariant i >= 0 && (i == 0 || a[0] >= 0)] { a[i] = -1; i = i + 1 } i }
  public Either(a : array[int], b : array[int], n : int) : int
    [requires n > 0 && n <= a.Length && n <= b.Length && b[0] >= 0, writes b, ensures b[0] >= 0]
  { mutable i = 0; while (i < n) { def c = if (i > 0) a else b; c[0] = -1; i = i + 1 } i }
}
''', ['cannot prove that the loop keeps `i <= 5\'', 'cannot prove that the loop keeps `i <= n\'',
     'cannot prove that the loop keeps `i >= 0 && (i == 0 || a[0] >= 0)\'', "cannot prove that `Either' ensures `b[0] >= 0'"])

# one broken example of each kind of thing a method with a contract has to show
refused('kinds', '''using Nemerle.Imperative;
using Nemerle.Collections;
class Box { public mutable N : int; }
module M {
public ForRule(n : int) : int [requires n >= 0 && n < 50, ensures value >= 0] { mutable s = 0; for (mutable i = 0; i < n; i++) [invariant s <= 3 && s >= 0 && i >= 0] { s = s + 1 } s }
public Nested(n : int) : int [requires n >= 0 && n < 50, ensures value >= 0] { mutable i = 0; while (i < n) { mutable j = 0; while (j < n) [invariant j <= 2] { j = j + 1 } i = i + 1 } i }
public InLambda(xs : list[int]) : int [ensures value >= 0] { xs.Iter(x => { mutable j = 0; while (j < x) [invariant j <= 2] { j = j + 1 } }); 0 }
public InLocal(n : int) : int [requires n >= 0 && n < 50, ensures value >= 0] { def f(k) { mutable j = 0; while (j < k) [invariant j <= 2] { j = j + 1 } j } def r = f(n); if (r < 0) 0 else r }
public EnsureLambda(xs : list[int]) : int [ensures value >= 0] { xs.Iter(x => { def y = x + 1; System.Console.WriteLine(y) }); 0 }
public Early(n : int) : int [requires n >= 0, ensures value > 0] { when (n == 7) return 0; 1 }
public Div(n : int) : int [ensures value == value] { 10 / n }
public Cast(o : object) : int [ensures value == value] { (o :> string).Length }
public Null(b : Box) : int [ensures value == value] { def c = if (b == null) null else b; c.N }
public Narrow(n : int) : byte [ensures value >= 0] { n :> byte }
public Cont(n : int) : int [requires n >= 0 && n < 50, ensures value >= 0] { mutable i = 0; while (i < n) [invariant i != 5] { i = i + 1; when (i == 3) continue; when (i > 20) break } i }
public InTry(n : int) : int [requires n >= 0 && n < 50, ensures value == 0] { try { if (n > 3) 1 else 0 } finally { () } }
public InMatch(o : option[int]) : int [ensures value > 0] { match (o) { | Some(x) => x | None => 1 } }
public Yield(n : int) : int [requires n > 0, ensures old(n) == n && value > n] { n }
}
''', [
    'the loop keeps `s <= 3 && s >= 0 && i >= 0\'', *['the loop keeps `j <= 2\''] * 3, "`Early' ensures `value > 0': it is false for n = 7",
    'never stops with an exception here: it is false for n = 0', 'never stops with an exception here: it is false for n = 256',
    *['cannot prove that the program never stops with an exception here'] * 3, 'the loop keeps `i != 5\'',
    "`InTry' ensures `value == 0': it is false for n = 4", "`InMatch' ensures `value > 0'", "`Yield' ensures `old(n) == n && value > n'"])

# (and a number that has to fit its range type)
refused('ranges', '''subtype Percent : int [range 0 .. 100];
module M {
public Bad(x : Percent) : Percent [ensures value >= 0] { x.Value + 1 }
public Mid(x : int) : int [requires x > 5, ensures value >= 0] { def p : Percent = x; p.Value }
public Give(x : int) : int [ensures value >= 0] { Take(x) }
public Take(p : Percent) : int [ensures value >= 0] { p.Value }
}
''', [
    f'never stops with an exception here: it is false for x = {n}' for n in (100, 101, 101)])

# what a proved library asks of its callers, and what it says
source = work / 'plib.n'
source.write_text(r'''public rule Writer { exclusive; }
public rule Reader { shared; }
public sealed class Counter { public mutable Count : int; public mutable Other : int; }
public Step(counter[Writer] : Counter, limit : int) : void \ {IO, State, Throw}
  [requires counter.Count >= 0 && counter.Count < limit, writes counter.Count, ensures counter.Count == old(counter.Count) + 1]
{ counter.Count = counter.Count + 1 }
public Pick(a[Reader] : array[int], i : int) : int
  [requires i >= 0 && i < a.Length, ensures value == a[i]] { a[i] }
public Spin(n : int) : int
  [requires n >= 0, ensures value == n] { if (n == 0) 0 else Spin(n) }
public Down(n : int) : int
  [requires n >= 0 && n < 1000, ensures value == n] { if (n == 0) 0 else 1 + Down(n - 1) }
''', encoding='utf-8')
plib = library('plib', source)
USES = [
    ('uses_room', '''Two(c[Writer] : Counter, n : int) : void \\ {IO, State, Throw}
  [requires c.Count >= 0 && c.Count < n, writes c.Count, ensures c.Count >= 0]
{ Step(c, n); Step(c, n) }''', ["cannot prove that `Step' may be called here: it requires `counter.Count >= 0 && counter.Count < limit'"]),
    ('uses_wrong', '''Two(c[Writer] : Counter, n : int) : void \\ {IO, State, Throw}
  [requires c.Count >= 0 && c.Count < n, writes c.Count, ensures c.Count == old(c.Count)]
{ Step(c, n) }''', ["cannot prove that `Two' ensures `c.Count == old(c.Count)'"]),
    ('uses_bound', "A(a[Reader] : array[int]) : int [ensures value == value] { Pick(a, 0) }", ["cannot prove that `Pick' may be called here: it requires `i >= 0 && i < a.Length'"]),
    ('uses_other', '''F(c[Writer] : Counter) : void \\ {IO, State, Throw}
  [requires c.Count == 0 && c.Other == 5, writes c.Count, writes c.Other, ensures c.Other == 6]
{ Step(c, 3) }''', ["cannot prove that `F' ensures `c.Other == 6'"]),
]
each(USES)(lambda row: refused(row[0], 'using plib;\n' + row[1] + '\n', row[2], '-verified-library:' + plib))
source = work / 'uses.n'
source.write_text('''using plib;
Two(c[Writer] : Counter, n : int) : void \\ {IO, State, Throw}
  [requires c.Count >= 0 && c.Count < 10 && n == 12, writes c.Count, ensures c.Count == old(c.Count) + 2 && c.Other == old(c.Other)]
{ Step(c, n); Step(c, n) }
A(n : int) : int [requires n >= 0 && n < 9, ensures value == n] { Spin(n) }
B(n : int) : int [requires n >= 0 && n < 9, ensures value == n] { Down(n) }
''', encoding='utf-8')
code, out, directory = ncc('uses', [source], '-verified-library:' + plib)
words = report(directory)
check('a proved library: what it ensures, what it leaves alone, and which of its methods end',
      code == 0 and 'not shown, it calls plib.Spin, which is not shown to end' in words and 'yes, it calls plib.Down, which ends' in words, out[-2000:] + words[-1500:])

if failures:
    raise SystemExit(f'{len(failures)} proof check(s) failed: ' + ', '.join(failures))
shutil.rmtree(work, ignore_errors=True)
print('All proof checks passed.')
