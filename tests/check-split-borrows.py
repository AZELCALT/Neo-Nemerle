#!/usr/bin/env python3
"""Split borrows: two elements of one array may be borrowed together, exclusively or one of them exclusively, when
their indices are known to differ: two constants, `i' and `i + 1', or a condition on the way (`when (i != j)', the else
branch of `if (i == j)', a `when (i == j) throw', `requires i < j'), over immutable indices. Otherwise the borrows
overlap, as Rust's do."""
import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-split-borrows-'))
print('Split borrow checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = ('rule Owner { owned; } rule Reader { shared; } rule Writer { exclusive; } '
       'class File { public mutable N : int; public this(n : int) { N = n } } '
       'Swap(x[Writer] : File, y[Writer] : File) : void { def t = x.N; x.N = y.N; y.N = t } Bump(x[Writer] : File) : void { x.N++ } '
       'Pair(x[Reader] : File, y[Writer] : File) : void { y.N = x.N } ')
ARR = 'let a[Owner] : array[File : Owner] = array[File(1), File(2), File(3)]; '
RUN = 'Run(a[Writer] : array[File : Owner], i : int, j : int) : void '
SHOW = ' Main() : void { ' + ARR + 'Run(a, 0, 2); System.Console.WriteLine(a[0].N.ToString() + a[1].N.ToString() + a[2].N.ToString()) }'
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('constants', PRE + 'Main() : void { ' + ARR + 'Swap(a[0], a[1]); System.Console.WriteLine(a[0].N) }', '2'),
    ('same-constant', PRE + 'Main() : void { ' + ARR + 'Swap(a[0], a[0]) }', '!an exclusive borrow is still active'),
    ('unknown', PRE + RUN + '{ Swap(a[i], a[j]) }' + SHOW, '!known to differ'),
    ('guard', PRE + RUN + '{ when (i != j) Swap(a[i], a[j]) }' + SHOW, '321'),
    ('guard-less-than', PRE + RUN + '{ when (i < j) Swap(a[i], a[j]) }' + SHOW, '321'),
    ('guard-conjunction', PRE + RUN + '{ when (i >= 0 && i != j) Swap(a[i], a[j]) }' + SHOW, '321'),
    ('else-branch', PRE + RUN + '{ if (i == j) Bump(a[i]) else Swap(a[i], a[j]) }' + SHOW, '321'),
    ('throw-guard', PRE + RUN + '{ when (i == j) throw System.ArgumentException(); Swap(a[i], a[j]) }' + SHOW, '321'),
    ('requires', PRE + RUN + '[requires i < j] { Swap(a[i], a[j]) }' + SHOW, '321'),
    ('offset', PRE + 'Run(a[Writer] : array[File : Owner], i : int) : void { Swap(a[i], a[i + 1]) } Main() : void { ' + ARR + 'Run(a, 1); System.Console.WriteLine(a[1].N.ToString() + a[2].N.ToString()) }', '32'),
    ('same-offset', PRE + 'Run(a[Writer] : array[File : Owner], i : int) : void { Swap(a[i + 1], a[i + 1]) } Main() : void { }', '!an exclusive borrow is still active'),
    ('guard-ends', PRE + RUN + '{ when (i != j) Bump(a[i]); Swap(a[i], a[j]) }' + SHOW, '!known to differ'),
    ('mutable-index', PRE + 'Run(a[Writer] : array[File : Owner], j : int) : void { mutable i = 0; when (i != j) Swap(a[i], a[j]) } Main() : void { }', '!known to differ'),
    ('shared-and-exclusive', PRE + RUN + '{ when (i != j) Pair(a[i], a[j]) }' + SHOW, '121'),
    ('shared-and-exclusive-same', PRE + 'Run(a[Writer] : array[File : Owner], i : int) : void { Pair(a[i], a[i]) } Main() : void { }', '!a shared borrow is still active'),
    ('two-owners', PRE + 'Main() : void { let f[Owner] : File = File(1); Swap(f, f) }', '!an exclusive borrow is still active'),
    ('classic', 'Main() : void { def a = array[1, 2]; def t = a[0]; a[0] = a[1]; a[1] = t; System.Console.WriteLine(a[0]) }', '2'),
]
failed = []
for name, source, want in CASES:
    main = work / (name.replace('-', '_') + '.n')
    main.write_text(source + '\n')
    out = main.with_suffix('.exe')
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(out), '-target-references:' + str(tc / 'references'),
                        '-no-color'], capture_output=True, text=True, timeout=300)
    text = r.stdout + r.stderr
    if want.startswith('!'):
        ok = r.returncode != 0 and want[1:] in text
    else:
        ok = r.returncode == 0
        if ok:
            run = subprocess.run(['dotnet', str(out.with_suffix('.dll') if out.with_suffix('.dll').exists() else out)],
                                 capture_output=True, text=True, timeout=120, cwd=work)
            text = run.stdout + run.stderr
            ok = run.stdout.strip().replace('\n', '|') == want
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print(text[-1500:])
if failed:
    raise SystemExit(f'{len(failed)} split borrow check(s) failed: ' + ', '.join(failed))
print('All split borrow checks passed.')
