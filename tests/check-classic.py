#!/usr/bin/env python3
"""The classic testsuite (testsuite/positive) on the new compiler: old Nemerle code keeps working.

Every file is compiled, and run when it has a `Main'; what it prints is compared with its BEGIN-OUTPUT block.
tests/classic-known.txt lists the files that do not pass, with how far each one gets. A file doing worse than its entry
there (or failing without one) fails this check. `--update' writes the list again: read the difference before keeping it."""
import argparse, os, pathlib, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--references', type=pathlib.Path, required=True)
p.add_argument('--update', action='store_true')
p.add_argument('--known', type=pathlib.Path, help='the list to use (default: tests/classic-known.txt)')
p.add_argument('--jobs', type=int, default=max(1, min(4, (os.cpu_count() or 2) // 2)))
p.add_argument('names', nargs='*', help='only these files (without .n)')
a = p.parse_args()
repo = pathlib.Path(__file__).resolve().parents[1]
tools, references = a.toolchain.resolve(), a.references.resolve()
known_file = a.known or repo / 'tests/classic-known.txt'
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-classic-'))
# worst to best
STATES = ['does-not-compile', 'runs-differently', 'passes']


def module(fixture):
    # A file is its module. `classic_': so a test called `string' or `type' does not hide that name from its own code.
    return 'classic_' + re.sub(r'\W', '_', fixture.stem)


def lines(text, fixture):
    # a type's full name now starts with the file's module (and is nested in it); the classic outputs do not have it
    text = re.sub(r'\b%s[+.]' % re.escape(module(fixture)), '', text.replace('\r\n', '\n'))
    return [l.rstrip() for l in text.strip().split('\n')]


def header(text, key):
    return [w for line in re.findall(r'^// *%s: *([^\r\n]*)' % key, text, re.M) for w in re.split(r'[,\s]+', line.strip()) if w]


def compile(fixture, folder):
    """Compile a fixture into `folder', its companion libraries (REFERENCE, MACRO) before it."""
    source = folder / (module(fixture) + '.n')
    shutil.copy2(fixture, source)
    text = source.read_text(encoding='utf-8-sig', errors='replace')
    library = 'Main' not in text
    output = folder / (source.stem + ('.dll' if library else '.exe'))
    command = ['dotnet', str(tools / 'ncc.exe'), str(source), '-source-root:' + str(folder), '-no-color', '-nowarn:10003',
               '-out:' + str(output), '-launcher-', '-target-references:' + str(references),
               '-r:' + str(tools / 'Nemerle.Compiler.dll')]
    if library:
        command.append('-target:library')
    command += [o for line in re.findall(r'^// *OPTIONS: *([^\r\n]*)', text, re.M) for o in line.split()]
    for name in header(text, 'REFERENCE') + header(text, 'MACRO'):
        companion = fixture.with_name(re.sub(r'\.(dll|n)$', '', name) + '.n')
        if not companion.is_file() or companion == fixture:
            continue
        built, _, code, log = compile(companion, folder)
        if code:
            return output, library, code, 'companion %s: %s' % (companion.stem, log)
        command += ['-r:' + str(built), '-macros:' + str(built)]
    ran = subprocess.run(command, cwd=folder, text=True, capture_output=True, timeout=300)
    return output, library, ran.returncode, '\n'.join([l for l in (ran.stdout + ran.stderr).splitlines() if 'error' in l][:4])


def check(fixture):
    folder = work / fixture.stem
    folder.mkdir()
    text = fixture.read_text(encoding='utf-8-sig', errors='replace')
    try:
        output, library, code, errors = compile(fixture, folder)
        if code:
            return 'does-not-compile', errors
        if library:
            return 'passes', ''
        shutil.copy2(tools / 'ncc.runtimeconfig.json', output.with_suffix('.runtimeconfig.json'))
        for name in ('Nemerle.dll', 'Nemerle.Compiler.dll'):
            shutil.copy2(tools / name, folder / name)
        ran = subprocess.run(['dotnet', str(output)], cwd=folder, text=True, capture_output=True, timeout=120,
                             stdin=subprocess.DEVNULL)
        expected = re.search(r'BEGIN-OUTPUT\r?\n(.*?)END-OUTPUT', text, re.S)
        if ran.returncode or expected and lines(ran.stdout, fixture) != lines(expected.group(1), fixture):
            return 'runs-differently', (ran.stdout + ran.stderr)[-600:]
        return 'passes', ''
    except subprocess.TimeoutExpired as error:
        return ('does-not-compile' if 'ncc.exe' in str(error.cmd) else 'runs-differently'), 'timed out'
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# name, program, what it prints (split at white space): classic code that newer features broke once
CASES = [
    ('lambdas-in-a-list', r'''class C { public static F(ts : list[int]) : int { mutable last = 0;
  foreach (t in ts) { def fs = [fun() { last += t }, () => last += 10 * t]; foreach (f in fs) f() }
  def one = [fun(x) { x + last }]; one.Head(1) } }
System.Console.WriteLine(C.F([1, 2]));
''', '34'),
    ('equality-and-hash-code', r'''using Nemerle; using Nemerle.Extensions;
[Record, StructuralEquality, StructuralHashCode] class Order { public Id : int; public Name : string; }
def a = Order(1, "x"); def b = Order(1, "x"); def c = Order(2, "x");
System.Console.WriteLine($"$(a.Equals(b)) $(a.GetHashCode() == b.GetHashCode()) $(a.Equals(c))");
''', 'True True False'),
    ('def-names-the-same-value', r'''class D { public mutable Items : System.Collections.Generic.List[int] = System.Collections.Generic.List(); public this() {} }
First(a : array[int]) : void { a[0] = 50 }
Go() : void
{
  mutable a = array[1, 2]; def b = a; a[0] = 9; System.Console.WriteLine(b[0]); First(b); System.Console.WriteLine(a[0]);
  mutable l = System.Collections.Generic.List.[int](); def m = l; l.Add(1); System.Console.WriteLine(m.Count);
  def d = D(); def items = d.Items; d.Items.Add(1); System.Console.WriteLine(items.Count);
  def rows = array[array[1], array[2]]; def row = rows[1]; rows[1][0] = 5; System.Console.WriteLine(row[0]);
  mutable pair = (array[1], 2); def (arr, n) = pair; arr[0] = 6; System.Console.WriteLine(pair[0][0] + n);
  mutable k = array[1]; def c = copy k; k[0] = 2; System.Console.WriteLine(c[0]);
  mutable z = 1; def w = z; z = 2; System.Console.WriteLine(w);
}
Go();
mutable top = System.Collections.Generic.List.[int](); def same = top; top.Add(3); System.Console.WriteLine(same.Count);
''', '9 50 1 1 5 8 1 1 1'),
    ('name-reused-as-the-other-kind', r'''Go() : void { def x = 10; mutable x = 20 + x; x += 1; def f = () => x; def x = x * 2; mutable s = "a"; def s = s + "b"; def s = s.Length;
  System.Console.WriteLine($"$x $(f()) $s") }
Go();
''', '62 31 2'),
    ('struct-field-add', r'''public struct In { public mutable d : int; public this(x : int) { d = x } }
public class Db { public mutable root : In = In(1); public Go() : void { root.d += 5; } }
def b = Db(); b.Go(); System.Console.WriteLine(b.root.d);
''', '6'),
    ('struct-field-increment', r'''public struct In { public mutable d : int; public mutable l : list[int]; public this(x : int) { d = x; l = [] } }
public class Db { public mutable root : In = In(1); public Go() : void { root.d++; } }
def b = Db(); b.Go(); System.Console.WriteLine(b.root.d);
''', '2'),
    ('struct-element-add', r'''public struct In { public mutable d : int; public mutable l : list[int]; public this(x : int) { d = x; l = [] } }
def a = array[In(1)]; a[0].d += 5; System.Console.WriteLine(a[0].d);
''', '6'),
    ('classic-using-io', r'''using Nemerle;
IO.printf("%d\n", 3);
''', '3'),
    ('classic-using-extensions', r'''using Nemerle.Extensions;
class P { public mutable X : int; public mutable Y : int; }
def p = P() <- { X = 10; Y = 20; };
System.Console.WriteLine(p.X + p.Y);
''', '30'),
    ('trace-module', r'''using Nemerle.Diagnostics; using Nemerle.DiagnosticsMacros; using Nemerle.IOMacros;
[Trace(printf("in %s\n", _method))] module B { public m() : void { System.Console.WriteLine("m") } }
B.m();
''', 'in m m'),
    ('overloaded-function-value', r'''class A { public static F() : int { 0 } public static F(_ : string) : int { 1 } }
Run() : void { def f = A.F; System.Console.WriteLine(f("")); } Run();
''', '1'),
    ('struct-constructor-value', r'''struct A { public x : int; public this(_ : string) { x = 1 } }
Run() : void { def f = A; System.Console.WriteLine(f("").x); } Run();
''', '1'),
    ('struct-empty-constructor-value', r'''struct A { public x : int; public this(_ : string) { x = 1 } }
Run() : void { def g = A; System.Console.WriteLine(g().x); } Run();
''', '0'),
    ('named-indexer-base', r'''public class T { public this() {} public virtual Foox[i : int] : int { get { i } set { ignore(value) } } public virtual Foox[i : int, j : int] : int { get { i + j } set { ignore(value) } } }
public class D : T { public this() {} public override Foox[i : int] : int { get { 1 } set { base.Foox[i] = value } } }
D().Foox[1] = 2;
System.Console.WriteLine("ok");
''', 'ok'),
    ('named-indexer-this', r'''public class T { public this() {} public Foox[i : int] : int { get { i } set { ignore(value) } } public Foox[i : int, j : int] : int { get { i + j } set { ignore(value) } } public Go() : void { this.Foox[1] = 2 } public Go2() : void { this.Foox[1, 1] = 2 } }
T().Go(); System.Console.WriteLine("ok");
''', 'ok'),
    ('mutable-tuple-call', r'''using Nemerle.Imperative;
mutable calls = 0;
P() : int * string { calls++; (1, "x") }
Q() : (int * int) * int { ((1, 2), 3) }
Run() : void
{
  mutable (a, b) = P();
  a += 1; b += "y";
  System.Console.WriteLine($"$a $b $calls");
  for (mutable (i, n) = (0, P()[0]); i < 2; i++) System.Console.Write($"$i$n ");
  mutable pair = (5, 6);
  mutable (c, d) = pair;
  c = d; pair = (0, 0);
  System.Console.WriteLine($"$c $d");
  mutable (x, y) = (1, 2);
  x = y;
  System.Console.WriteLine(x)
}
Run();
''', '2 xy 1 01 11 6 6 2'),
    ('parameter-named-as-value', r'''def a = 1;
def g (a) { a.Length }
System.Console.WriteLine (g ("abc") + a);
def ops = System.Collections.Generic.List ();
ops.Add (1);
System.Console.WriteLine (ops.GetType().GetGenericArguments()[0].Name);
''', '4 Int32'),
    ('local-named-as-value', r'''def a = 1;
def g () { def a = "abc"; a.Length }
System.Console.WriteLine (g () + a);
def ops = System.Collections.Generic.List ();
ops.Add (1);
System.Console.WriteLine (ops.GetType().GetGenericArguments()[0].Name);
''', '4 Int32'),
    ('redefined-functions', r'''using Nemerle.Collections;

def g (a) { a [0] = 12; }
def a = array [1, 2];
g (a);

def g (a) { a [0][0] = 12; }
def a = array [array [1]];
g (a);

def operations = Nemerle.Collections.Hashtable ();
operations.Add ("+", fun (arr) { assert(arr.Length == 2); arr[0] + arr[1] });
System.Console.WriteLine ( operations ["+"] (array [1,2]));
''', '3'),
    ('array-2d-copy', r'''Run() : void { def a = array.[2] [[1, 2], [3, 4]]; mutable a1 = a; def b = a1; a1 = null; System.Console.WriteLine(b[1, 1]); } Run();
''', '4'),
    ('array-2d-3d-copy', r'''Run() : void
{
  mutable a = array.[2] [[1, 2], [3, 4]];
  def b = copy a;
  a[1, 1] = 9;
  System.Console.WriteLine(b[1, 1]);
  System.Console.WriteLine(b.Length + b.GetLength(0));
  mutable total = 0;
  foreach (x in b) total += x;
  System.Console.WriteLine(total);
  mutable c : array[3, int] = array(2, 2, 2);
  c[1, 1, 1] = 5;
  def d = copy c;
  c = null;
  System.Console.WriteLine(d[1, 1, 1])
}
Run();
''', '4 6 10 5'),
]


def check_case(case):
    name, text, expected = case
    folder = work / ('case-' + name)
    folder.mkdir()
    source = folder / 'main.n'
    source.write_text(text)
    output = folder / 'main.exe'
    compiled = subprocess.run(['dotnet', str(tools / 'ncc.exe'), str(source), '-source-root:' + str(folder), '-no-color',
                               '-out:' + str(output), '-launcher-', '-target-references:' + str(references)],
                              cwd=folder, text=True, capture_output=True, timeout=300)
    if compiled.returncode:
        return name, compiled.stdout + compiled.stderr
    shutil.copy2(tools / 'Nemerle.dll', folder)
    shutil.copy2(tools / 'ncc.runtimeconfig.json', output.with_suffix('.runtimeconfig.json'))
    ran = subprocess.run(['dotnet', str(output)], cwd=folder, text=True, capture_output=True, timeout=120)
    return name, '' if ran.returncode == 0 and ran.stdout.split() == expected.split() else ran.stdout + ran.stderr


if not a.names:
    with ThreadPoolExecutor(a.jobs) as pool:
        wrong = [(n, log) for n, log in pool.map(check_case, CASES) if log]
    for name, log in wrong:
        print('FAIL: %s\n%s' % (name, log[:1500]))
    if wrong:
        sys.exit('%d classic cases broke' % len(wrong))
    print('PASS: %d classic cases' % len(CASES))


# Functions typed in parallel that use one anonymous class: made once (it was made twice in one compilation of three).
def anonymous(_):
    folder = pathlib.Path(tempfile.mkdtemp(prefix='anonymous-', dir=work))
    source = folder / 'anonymous.n'
    source.write_text('using Nemerle.Extensions;\n' + ''.join(
        'public F%d(a : int, b : string) : object { new (a = a, b = b) }\n' % i for i in range(12)))
    r = subprocess.run(['dotnet', str(tools / 'ncc.exe'), str(source), '-source-root:' + str(folder), '-no-color', '-target:library',
                        '-out:' + str(folder / 'a.dll'), '-launcher-', '-target-references:' + str(references)],
                       cwd=folder, text=True, capture_output=True, timeout=300)
    return '' if r.returncode == 0 else r.stdout + r.stderr


if not a.names:
    with ThreadPoolExecutor(a.jobs) as pool:
        wrong = [log for log in pool.map(anonymous, range(12)) if log]
    if wrong:
        sys.exit('%d of 12 compilations with anonymous classes failed\n%s' % (len(wrong), wrong[0][:1500]))
    print('PASS: functions typed in parallel share an anonymous class')

fixtures = sorted((repo / 'testsuite/positive').glob('*.n'))
if a.names:
    fixtures = [f for f in fixtures if f.stem in a.names]
with ThreadPoolExecutor(a.jobs) as pool:
    results = dict(zip([f.stem for f in fixtures], pool.map(check, fixtures)))
shutil.rmtree(work, ignore_errors=True)

if a.update:
    assert not a.names, '--update needs every file'
    known_file.write_text('# Files of testsuite/positive that do not pass; written by tests/check-classic.py --update\n'
                          + ''.join('%s %s\n' % (n, s) for n, (s, _) in results.items() if s != 'passes'))
known = dict(l.split() for l in known_file.read_text().splitlines() if l and not l.startswith('#'))
worse = [n for n, (s, _) in results.items() if STATES.index(s) < STATES.index(known.get(n, 'passes'))]
better = [n for n, (s, _) in results.items() if STATES.index(s) > STATES.index(known.get(n, 'passes'))]
for name in worse:
    print('FAIL: classic %s: %s, was: %s\n%s' % (name, results[name][0], known.get(name, 'passes'), results[name][1]))
if better:
    print('Better than listed (run with --update to keep it so):', ', '.join(better))
passing = sum(s == 'passes' for s, _ in results.values())
if worse:
    sys.exit('%d classic files broke' % len(worse))
print('PASS: %d of %d classic files pass, and none does worse than before' % (passing, len(results)))
