#!/usr/bin/env python3
"""Incremental builds with claims: after each edit, `-incremental' says and makes what compiling everything does -- the same
errors and warnings, the same code -- while the files that no proof needs again keep the code and the proofs they had.

The edits change functions that proofs in other files read, break those proofs, mend them, add writes to a class's fields
from another file, and change claims themselves. Then random edits do the same. --seed and --rounds choose those."""

import argparse
import concurrent.futures
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'build'))
from tooling import net10_csc

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--references', type=pathlib.Path)
p.add_argument('--rounds', type=int, default=12, help='how many random edits (default: 12)')
p.add_argument('--seed', type=int, default=1)
p.add_argument('--keep', action='store_true', help='keep the work folder')
a = p.parse_args()
T = a.toolchain.resolve()
R = (a.references or T / 'references').resolve()
repo = pathlib.Path(__file__).resolve().parents[1]
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-claims-incremental-'))
print('Incremental claim checks:', work, flush=True)

dump = work / 'il-dump.dll'
subprocess.run(['dotnet', str(net10_csc()), '-nologo', '-nostdlib+', '-target:exe', '-out:' + str(dump),
                *['-r:' + str(r) for r in sorted(R.glob('*.dll'))], '-r:' + str(T / 'Mono.Cecil.dll'),
                str(repo / 'build/il-dump.cs')], check=True)
(work / 'il-dump.runtimeconfig.json').write_text((T / 'ncc.runtimeconfig.json').read_text())
shutil.copy(T / 'Mono.Cecil.dll', work)

FILES = {
    'math.n': '''Twice(x : int) : int { if (x > 1000) 2000 else if (x < 0) 0 else x + x }
Small(n : int) : int { if (n < 0) 0 else if (n > 50) 50 else n }
Step(n : int) : int { Small(n) + 1 }
Other(n : int) : int { n + 0 }
''',
    'contract.n': '''using Nemerle.Assertions;
public Root(n : int) : int
  ensures value >= 0
{ math.Twice(n) }
''',
    'local.n': '''public Near(n : int) : int
{
  def s = math.Step(n);
  property { math.Step(x) >= 1 }
  s
}
''',
    'lemma.n': '''property { math.Small(x) <= 50 }
public Nothing() : int { 1 }
''',
    'account.n': '''public class Account
{
  public mutable Money : int;
  public mutable Seen : int;
  fact { Money >= 0 }
  public Add(n : int) : void { when (n > 0 && Money < 1000 && n < 1000) Money = Money + n }
}
''',
    'pay.n': '''public Pay(a : account.Account, n : int) : void { a.Money = if (n > 0) n else 0 }
public Look(a : account.Account) : int { a.Money + 1 }
''',
    'counter.n': '''using Nemerle.Assertions;
public class Counter
{
  mutable c : int;
  public Next(k : int) : int
    ensures value >= 1
  { c = math.Small(k); c + 1 }
}
''',
    'use.n': '''public class Use
{
  mutable last : int;
  public Go(t : counter.Counter, k : int) : int
  {
    last = t.Next(k);
    fact { last >= 1 }
    last
  }
}
''',
    'plain.n': '''public Text(n : int) : string { def f = x => x + n; f(1).ToString() }
public Crash(k : int) : int { def z = 0; k / z }
''',
    'main.n': '''def t = counter.Counter();
def a = account.Account();
pay.Pay(a, 7);
System.Console.WriteLine(contract.Root(4) + local.Near(2) + a.Money + use.Use().Go(t, 3));
System.Console.WriteLine(plain.Text(3));
''',
}

# (what to replace in which file; what the build then says, or None when it is accepted; files that must keep their code.
# Not among those: a file with a function that writes to an object it is given, which is always compiled again, and one
# with a statement about every value inside a method, which other files' proofs may use)
STEPS = [
    ('nothing changes', None, None, ['contract.n', 'account.n', 'counter.n', 'use.n', 'plain.n']),
    ('a file no proof reads', ('plain.n', 'x + n', 'x - n'), None, ['math.n', 'contract.n', 'counter.n', 'use.n']),
    # (use.n's proof looks at what `t.Next' may change, and that goes on into math.n)
    ('a function under a contract', ('math.n', '2000', '1999'), None, ['plain.n']),
    ('a function under a contract, wrongly', ('math.n', 'if (x < 0) 0 else', 'if (x < 0) x else'), None, ['plain.n']),
    ('and back', ('math.n', 'if (x < 0) x else', 'if (x < 0) 0 else'), None, ['plain.n']),
    ('a fact two calls away is broken', ('math.n', 'if (n < 0) 0', 'if (n < 0) n'), 'math.Step(x) >= 1', None),
    ('a statement about every value is broken', ('math.n', 'if (n < 0) n else if (n > 50) 50', 'if (n < 0) 0 else if (n > 50) 60'), 'math.Small(x) <= 50', None),
    ('mended', ('math.n', '60', '50'), None, ['plain.n']),
    ('a write from another file breaks a fact', ('pay.n', 'if (n > 0) n else 0', 'n'), 'Money >= 0', None),
    ('that write is mended', ('pay.n', 'a.Money = n', 'a.Money = if (n < 3) 3 else n'), None, ['math.n', 'contract.n', 'plain.n']),
    ('a new write', ('plain.n', 'k / z }', 'k / z }\npublic Take(a : account.Account) : void { a.Money = 0 - 1 }'), 'Money >= 0', None),
    ('a new write that is right', ('plain.n', '0 - 1', '0 + 1'), None, None),
    ('a write to another field', ('pay.n', 'a.Money + 1', '{ a.Seen = 0 - 5; a.Money + 1 }'), None, ['math.n', 'contract.n']),
    # (use.n's proofs may use the statements about every value in local.n)
    ('a new call to a function whose file is reused', ('local.n', '  s\n}', '  property { math.Other(x) >= x }\n  s\n}'), None, ['math.n']),
    ('which then changes', ('math.n', 'n + 0', 'n - 1'), 'math.Other(x) >= x', None),
    ('and is mended', ('math.n', 'n - 1', 'n + 0'), None, ['account.n', 'use.n']),
    ('a wrong claim in a method', ('use.n', 'fact { last >= 1 }', 'fact { last >= 2 }'), 'last >= 2', None),
    ('a right one', ('use.n', 'fact { last >= 2 }', 'fact { last > 0 }'), None, ['math.n']),
    ('a stronger fact of a class', ('account.n', 'fact { Money >= 0 }', 'fact { Money >= 2 }'), 'Money >= 2', None),
    ('the fact as it was', ('account.n', 'fact { Money >= 2 }', 'fact { Money >= 0 }'), None, None),
    ('a contract that is no longer kept', ('counter.n', 'c + 1', 'c - 1'), None, ['math.n', 'account.n', 'contract.n']),
    ('a contract kept again', ('counter.n', 'c - 1', 'c + 1'), None, ['math.n', 'account.n', 'contract.n']),
]

generated = re.compile(r'[\w<>`$@%&|^!=+*/.-]*(?:_N_|d__|<>)[\w<>`$@%&|^!=+*/.-]*')
def normalized(text):
    blocks, cur = [], []
    for line in text.splitlines(keepends=True):
        if line.startswith('type ') and cur: blocks.append(''.join(cur)); cur = []
        cur.append(generated.sub(lambda m: re.sub(r'\d+', '#', m.group(0)), line))
    if cur: blocks.append(''.join(cur))
    return ''.join(sorted(blocks))


class Project:
    """One copy of the files with a build state of its own; `full' forgets that state before each build."""
    def __init__(self, name, extra=(), full=False):
        self.d, self.extra, self.full = work / name, list(extra), full
        self.d.mkdir()

    def build(self, files):
        for f, text in files.items():
            if not (self.d / f).exists() or (self.d / f).read_text() != text: (self.d / f).write_text(text)
        out = self.d / 'main.exe'
        out.unlink(missing_ok=True)
        state = [] if self.full else ['-incremental:state']
        r = subprocess.run(['dotnet', str(T / 'ncc.exe'), *sorted(files), '-out:main.exe', *state, '-target-references:' + str(R), '-no-color', *self.extra],
                           cwd=self.d, capture_output=True, text=True, timeout=600, env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1', NEMERLE_CRASH_CHECK_DEBUG='1'))
        lines = (r.stdout + r.stderr).splitlines()
        self.notes = [l for l in lines if l.startswith('incremental: ')]
        self.said = sorted(set(l for l in lines if not l.startswith('incremental: ')))
        self.code = r.returncode
        self.il = normalized(subprocess.run(['dotnet', str(dump), str(out)], capture_output=True, text=True, check=True).stdout) if out.exists() and not r.returncode else ''
        return self

    def compiled(self): return {m.group(1) for l in self.notes if (m := re.match(r'incremental: (\S+) is compiled: ', l))}
    def whole(self): return any('everything is compiled' in l for l in self.notes)


failed = []
def check(name, ok, detail=''):
    print(('PASS: ' if ok else 'FAIL: ') + name + ('' if ok else '\n' + detail[-2500:]), flush=True)
    if not ok: failed.append(name)

def difference(a, b):
    import difflib
    return '\n'.join(list(difflib.unified_diff(a, b, 'full', 'incremental', lineterm='', n=1))[:40])

def same(name, full, others):
    for o in others:
        kind = name + ' (' + ' '.join([o.d.name, *o.extra]) + ')'
        check(kind, o.code == full.code and o.said == full.said and o.il == full.il,
              difference(full.said, o.said) + '\n' + difference(full.il.splitlines(), o.il.splitlines()) + '\n' + '\n'.join(o.notes))


try:
    full, plain, parallel = Project('full', full=True), Project('incremental'), Project('incremental-parallel', ['-parallel'])
    projects = [full, plain, parallel]
    pool = concurrent.futures.ThreadPoolExecutor(min(3, os.cpu_count() or 1))
    def step(files): list(pool.map(lambda x: x.build(files), projects))

    files = dict(FILES)
    step(files)
    check('the project is accepted', full.code == 0 and 'N10015' in ''.join(full.said), '\n'.join(full.said))
    same('first build', full, [plain, parallel])
    for name, edit, says, kept in STEPS:
        if edit:
            f, old, new = edit
            assert files[f].count(old) == 1, (name, old)
            files[f] = files[f].replace(old, new)
        step(files)
        said = '\n'.join(full.said)
        check(name + ': the full build', full.code == 0 if says is None else full.code != 0 and says in said, said)
        same(name, full, [plain, parallel])
        if kept is not None:
            again = [f for f in kept if f in plain.compiled()]
            check(name + ': what no proof needs is reused', not plain.whole() and not again, 'compiled again: ' + ', '.join(again) + '\n' + '\n'.join(plain.notes))

    # what a method may change is found through its calls: when only the called file changes, the reused one says it anew
    def records(folder):
        return sorted(re.findall(rb'(?:changes|races)\t[ -~]*', (folder / 'main.exe').read_bytes())) if (folder / 'main.exe').exists() else []
    calling = {
        'data.n': 'public class Box { public mutable N : int; public mutable Other : int; public mutable Third : int; }\n',
        'claim.n': 'public Set(b : data.Box) : int { b.Third = 1; fact { b.Third == 1 } b.Third }\n',
        'inner.n': 'public Fill(b : data.Box) : void { b.N = 3 }\n',
        'outer.n': 'public Put(b : data.Box) : void { inner.Fill(b) }\n',
        'main.n': 'def b = data.Box();\nouter.Put(b);\nSystem.Console.WriteLine(b.N);\n',
    }
    part, whole = Project('records'), Project('records-full', full=True)
    part.build(calling); whole.build(calling)
    before = records(part.d)
    check('records of a new build', part.code == whole.code == 0 and before != [] and before == records(whole.d),
          '\n'.join(part.said) + str(before) + str(records(whole.d)))
    calling['inner.n'] = 'public Fill(b : data.Box) : void { b.Other = 3 }\n'
    part.build(calling); whole.build(calling)
    after = records(part.d)
    check('records after a called method changes', part.code == whole.code == 0 and after != before and after == records(whole.d),
          '\n'.join(part.said + part.notes) + str(after) + str(records(whole.d)))

    # random edits: numbers and comparisons inside the functions, and all of them back now and then
    random.seed(a.seed)
    accepted = 0
    spots = re.compile(r'(?<![\w.])\d+(?!\w)|(?<= )(?:<|>|<=|>=)(?= )')
    good = dict(files)
    for i in range(a.rounds):
        if i % 4 == 3: files = dict(good)
        else:
            f = random.choice([f for f in files if f != 'main.n'])
            found = list(spots.finditer(files[f]))
            if not found: continue
            m = random.choice(found)
            new = str(random.choice([0, 1, 2, 3, 49, 50, 51, 1000])) if m.group().isdigit() else random.choice(['<', '>', '<=', '>='])
            files[f] = files[f][:m.start()] + new + files[f][m.end():]
        step(files)
        accepted += full.code == 0
        same('random edit %d of seed %d' % (i + 1, a.seed), full, [plain, parallel])
    print('random edits: %d, accepted %d' % (a.rounds, accepted), flush=True)
finally:
    if not a.keep: shutil.rmtree(work, ignore_errors=True)
print('Failed: ' + ', '.join(failed) if failed else 'All incremental claim checks passed.')
sys.exit(1 if failed else 0)
