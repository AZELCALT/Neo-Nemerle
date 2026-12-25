#!/usr/bin/env python3
"""Contract proofs with `ncc -prove:DIR'. Each sample proves with the compiler's own solver; a broken variant fails
exactly the obligation it breaks, with a counterexample; verified libraries carry summaries across assemblies, pinned
by digest. With --lean, Lean checks the same proof.lean files independently and must agree."""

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


# samples that prove, and how many obligations each has
PROVED = [('scalar_proof', 3), ('call_proof', 6), ('field_proof', 3), ('counter_call_proof', 6),
          ('counter_sequence_proof', 18), ('counter_branch_proof', 8), ('counter_loop_proof', 13),
          ('counter_exit_proof', 20), ('array_search_proof', 22), ('array_write_proof', 19), ('subtype_proof', 9)]
@each(PROVED)
def case(row):
    name, count = row
    code, out, directory = ncc(name, [samples / (name + '.n')])
    ok = code == 0 and f'all {count} obligations proved' in out
    words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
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
''', 7, 'step_2 = 1'),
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
''', 4, 'Report changes no field or element (ownership: it writes nothing it is given)'),
         # (several arrays: an exclusive one is no other argument's array, so writing it keeps the others)
         ('copy_arrays', COPY, 20, "dst is no other argument's array (ownership: it is an exclusive borrow)"),
         ('pick_arrays', '''using Nemerle.Imperative;
rule Reader { shared; }

Pick(a[Reader] : array[int], b[Reader] : array[int], first : int) : int
  [requires a.Length > 0 && b.Length > 0, ensures value == a[0] || value == b[0]]
{
  when (first > 0) return a[0];
  b[0]
}
''', 8, 'array_data1')]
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
''', 4, 'law of Map: each element is the function of the matching one'),
          ('law_quantifiers', LAWS, 11, 'for every k_x from 0 below')]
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
TYPED += [('fragment', FRAGMENT, 18, 'the product of')]
# (name, source, the obligations that fail)
FRAGMENT_BROKEN = [
    ('product_unbounded', '''Area(w : int, h : int) : int
  [requires 0 <= w && 0 <= h, ensures value >= 0]
{ w * h }
Main() : void { System.Console.WriteLine(Area(20, 30)) }
''', {'Contract1.check_1_body_overflow'}),
    ('lambda_if_broken', '''using Nemerle.Collections;
rule Reader { shared; }
Small(a[Reader] : array[int]) : int
  [requires a.Length == 2 && a.:ForAll(x => if (x < 0) true else x < 100), ensures value >= 0]
{ a[1] }
Main() : void { System.Console.WriteLine(Small(array[3, 4])) }
''', {'Contract1.check_2_postcondition'}),
    ('requires_call_broken', '''Half(x : int, y : int) : int
  [requires 0 <= x && x + y <= 100 && y >= 0, ensures value >= 0]
{ x }
UseBad(y : int) : int
  [requires 0 <= y, ensures value >= 0]
{ Half(y, y) }
Main() : void { System.Console.WriteLine(UseBad(3)) }
''', {'Contract2.check_1_call_precondition_overflow', 'Contract2.check_2_call_precondition'}),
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
TYPED += [('law_fold', FOLD, 17, 'the invariant chosen from the goal: (acc_fold1 >= 0) && (acc_fold1 <= array_length0) && (acc_fold1 <= k_fold1)'),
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
''', 4, 'law of Map')]
@each(TYPED)
def case(row):
    name, text, count, bound = row
    source = work / (name + '.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name, [source])
    words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
    ok = code == 0 and f'all {count} obligations proved' in out and bound in words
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
PLAIN = COPY.replace('rule Writer { exclusive; }\nrule Reader { shared; }\n\n', '').replace('dst[Writer]', 'dst').replace('src[Reader]', 'src')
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
    'placeholder_private': (True, 'an object made after the other value was bound is not that value', '2 proved runtime check(s) left out'),
    'placeholder_public': (True, 'there the separation is owed like a precondition, so the method\'s checks stay in the code', None),
    'placeholder_same': (False, 'they are the same object', None),
    'placeholder_mutable': (False, 'nothing shows they differ', None),
    'placeholder_returned': (False, 'they are the same object', None),
    'placeholder_owed': (False, "Mirror's callers must give different objects for them", None),
    'placeholder_value': (True, 'is also used as a function value', None),
    'summary_fresh': (True, 'inside the call at', '2 proved runtime check(s) left out'),
    'summary_same': (False, 'they are the same object', None),
    'summary_branch': (False, 'may be one of 2 values', None),
    'summary_virtual': (False, 'nothing shows they differ', None),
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
    words = (work / name / 'proof.txt').read_text(encoding='utf-8') if (work / name / 'proof.txt').exists() else ''
    proved, reason, left = EXPECT[name]
    ok = (r.returncode == 0) == proved and reason in words and 'argument separation' in words
    ok = ok and (left in r.stdout if left else 'left out' not in r.stdout)
    rejected = lean(work / name) if ok and proved else None
    check(f'{name}: ' + ('proved' if proved else 'not proved') + ' from the evidence of the calls'
          + (', Lean agrees' if rejected == set() else ''), ok and not rejected, r.stdout[-2000:] + '\n' + words[-1500:])

# a callee that writes and has no contract is not taken as unchanging
source = work / 'writer_feed.n'
source.write_text('''rule WriteCounter { exclusive; }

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
''', encoding='utf-8')
code, out, directory = ncc('writer_feed', [source])
check('a writing callee without a contract is refused', code != 0 and 'Clear needs an exported state contract' in out, out[-2000:])

# broken variants: (name, sample, change, the obligations that fail, a part of the counterexample)
BROKEN = [
    ('scalar_guard', 'scalar_proof', ('if (x < 100) x + 1 else x', 'if (x <= 100) x + 1 else x'),
     {'Contract1.check_2_postcondition'}, 'x0 = 100'),
    ('call_guard', 'call_proof', ('if (x < 100) Tick(x) else x', 'if (x <= 100) Tick(x) else x'),
     {'Contract2.check_1_call_precondition'}, 'x0 = 100'),
    ('call_body', 'call_proof', ('  {\n    x + 1\n  }', '  {\n    x\n  }'), {'Contract1.check_2_postcondition'}, 'x0 = '),
    ('array_alias', 'array_write_proof', ('&& index != other,', ','), {'Contract2.check_6_postcondition'}, 'x0 = 0, x1 = 0'),
    ('array_bound', 'array_write_proof', ('index < values.Length && 0', 'index <= values.Length && 0'),
     {'Contract2.check_1_array_write_bounds', 'Contract2.check_2_array_bounds'}, 'array_length0 = '),
]
@each(BROKEN)
def case(row):
    name, sample, (old, new), expected, example = row
    text = (samples / (sample + '.n')).read_text(encoding='utf-8')
    source = work / (name + '.n')
    source.write_text(text.replace(old, new, 1), encoding='utf-8')
    code, out, directory = ncc(name, [source])
    failed = set(re.findall(r'(Contract\d+\.check_\w+) at \S+ is not proved', out))
    words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
    ok = text != source.read_text(encoding='utf-8') and code != 0 and failed == expected and example in words
    rejected = lean(directory) if ok else None
    check(f'{name}: fails {", ".join(sorted(expected))} with a counterexample' + (', Lean agrees' if rejected is not None else ''),
          ok and (rejected is None or rejected == expected),
          out[-2000:] + (f'\nfailed: {failed}' if failed != expected else '') + (f'\nLean rejects: {rejected}' if rejected else ''))

@each(FRAGMENT_BROKEN)
def case(row):
    name, text, expected = row
    source = work / (name + '.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name, [source])
    failed = set(re.findall(r'(Contract\d+\.check_\w+) at \S+ is not proved', out))
    rejected = lean(directory) if code != 0 else None
    check(f'{name}: fails {", ".join(sorted(expected))}' + (', Lean agrees' if rejected is not None else ''),
          code != 0 and failed == expected and (rejected is None or rejected == expected),
          out[-2000:] + f'\nfailed: {failed}\nLean rejects: {rejected}')

# a quantified postcondition that one element breaks
source = work / 'law_broken.n'
source.write_text(LAWS.replace('  a[1] = 0;', '  a[1] = 1;'), encoding='utf-8')
code, out, directory = ncc('law_broken', [source])
failed = set(re.findall(r'(Contract\d+\.check_\w+) at \S+ is not proved', out))
rejected = lean(directory) if code != 0 else None
check('law_broken: fails Contract3.check_3_postcondition' + (', Lean agrees' if rejected is not None else ''),
      code != 0 and failed == {'Contract3.check_3_postcondition'} and (rejected is None or rejected == failed),
      out[-2000:] + f'\nfailed: {failed}\nLean rejects: {rejected}')

# a fold whose goal does not follow: the step cannot keep `value < a.Length'
source = work / 'fold_broken.n'
source.write_text(FOLD.replace('value <= a.Length', 'value < a.Length'), encoding='utf-8')
code, out, directory = ncc('fold_broken', [source])
failed = set(re.findall(r'(Contract\d+\.check_\w+) at \S+ is not proved', out))
rejected = lean(directory) if code != 0 else None
check('fold_broken: the postcondition fails' + (', Lean agrees' if rejected is not None else ''),
      code != 0 and 'Contract2.check_6_postcondition' in failed and (rejected is None or rejected == failed),
      out[-2000:] + f'\nfailed: {failed}\nLean rejects: {rejected}')

# contracts across files, and verified libraries pinned by digest
modules = samples / 'proof_modules'
code, out, directory = ncc('modules', [modules / 'proof_tick.n', modules / 'proof_bump.n'])
check('two files: a call proved from its callee\'s contract', code == 0 and 'all 8 obligations proved' in out, out[-2000:])


def library(name, source):
    code, out, directory = ncc(name, [source], '-prove-library')
    pin = re.search(r'Verified library pin (\S.*\.dll=[0-9a-f]{64})', out)
    check(f'{name}: proved and pinned', code == 0 and pin is not None, out[-2000:])
    return pin.group(1) if pin else ''


tick = library('proof_tick', modules / 'proof_tick.n')
code, out, directory = ncc('proof_bump', [modules / 'proof_bump.n'], '-verified-library:' + tick)
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
check('a caller uses the pinned summary, and the library says its method ends',
      code == 0 and 'using the verified summary from pinned DLL' in words and re.search(r'Tick, which ends', words) is not None
      and re.search(r"Trusted, not proved here: .*Tick's contract, from the pinned DLL", words) is not None, out[-2000:] + words[-2000:])
wrong = tick.rsplit('=', 1)[0] + '=' + '0' * 64
code, out, directory = ncc('proof_bump_wrong', [modules / 'proof_bump.n'], '-verified-library:' + wrong)
check('a wrong pin is refused', code != 0 and 'verified library digest mismatch' in out, out[-2000:])
arrays = library('proof_array', modules / 'proof_array.n')
code, out, directory = ncc('proof_array_caller', [modules / 'proof_array_caller.n'], '-verified-library:' + arrays)
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
check('a caller replays a library\'s array updates', code == 0 and 'by verified callee update' in words, out[-2000:])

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
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
rejected = lean(directory) if code == 0 else None
check('a library\'s unchanging methods and guarded effects reach callers in other assemblies'
      + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'helpers.Report changes no field or element' in words and "the effects of `Twice' are counted" in out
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
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
ends = dict(re.findall(r'^(\w+) at .*?\n(?:.*\n)*?  Terminates: (yes|not shown)', words, re.M))
check('termination: loop distances, recursion, cycles and callees (' + ', '.join(f'{k} {v}' for k, v in sorted(ends.items())) + ')',
      code == 0 and ends == {'Spin': 'not shown', 'CountDown': 'yes', 'Forever': 'not shown', 'UsesCount': 'yes', 'Even': 'yes',
                             'Odd': 'yes', 'UsesEven': 'yes', 'Ping': 'yes', 'Pong': 'yes'}
      and "`limit - counter.Count' goes down" not in words.split('Spin at')[1].split('\n\n')[0], out[-2000:] + '\n' + words[-3000:])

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
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
rejected = lean(directory) if code == 0 else None
check('loops without a written invariant prove from inferred ones' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'all ' in out and 'no element before index meets' in words
      and 'every element of values before i is what the loop writes there' in words
      and 'the elements of values from i on are as they were before the loop' in words and not rejected,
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
''', 14, ["`xs.Length' here, goes down"]),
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
''', 11, ['s is one of its 3 options', 'it calls variants_proofs.Width, which ends'])]


@each(DATA)
def case(row):
    name, text, count, needles = row
    source = work / (name + '_proofs.n')
    source.write_text(text, encoding='utf-8')
    code, out, directory = ncc(name + '_proofs', [source])
    words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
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
words = (directory / 'proof.txt').read_text(encoding='utf-8') if (directory / 'proof.txt').exists() else ''
rejected = lean(directory) if code == 0 else None
check('exceptions and handlers: all 16 obligations proved' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'all 16 obligations proved' in out and 'Throws: it may throw' in words
      and "Throws: no `throw' here can run" in words and not rejected,
      out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))
source = work / 'exceptions_broken.n'
source.write_text('''using Nemerle.Imperative;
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
''', encoding='utf-8')
code, out, directory = ncc('exceptions_broken', [source])
failed = set(re.findall(r'(Contract\d+\.check_\w+) at exceptions_broken\.(\w+)/', out))
broken = {method for _, method in failed}
check('exceptions and handlers: a catch, a finally and a handler answer that break the contract fail',
      code != 0 and broken == {'CatchKeeps', 'FinallyForgets', 'WrongAnswer', 'UnknownAnswer'}, out[-2000:])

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
check('nonlinear arithmetic: all 27 obligations proved' + (', Lean agrees' if rejected == set() else ''),
      code == 0 and 'all 27 obligations proved' in out and not rejected,
      out[-2000:] + ('\nLean rejects: ' + ' '.join(sorted(rejected)) if rejected else ''))
source = work / 'nonlinear_broken.n'
source.write_text('''BadSquare(x : int) : int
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
''', encoding='utf-8')
code, out, directory = ncc('nonlinear_broken', [source])
failed = set(re.findall(r'(Contract\d+\.check_\w+) at nonlinear_broken\.(\w+)/', out))
check('nonlinear arithmetic: a square above 0, a product too small, a rounding the wrong way, a negative remainder and an overflowing product fail',
      code != 0 and {method for _, method in failed} == {'BadSquare', 'BadGrows', 'BadHalf', 'BadDigit', 'Overflow'}
      and any(c.endswith('body_overflow') for c, m in failed if m == 'Overflow'), out[-2000:])

if failures:
    raise SystemExit(f'{len(failures)} proof check(s) failed: ' + ', '.join(failures))
shutil.rmtree(work, ignore_errors=True)
print('All proof checks passed.')
