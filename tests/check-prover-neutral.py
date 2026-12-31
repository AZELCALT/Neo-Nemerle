#!/usr/bin/env python3
"""Looking at a program does not change it: the library, the compiler, the Pascal grammar library and a file of late-settled types
are compiled with the search for code that always stops off, on, and with a `property' in a file of its own added (which
turns the prover on). Each time the generated code (build/il-dump.cs) must be the same. (With a claim the DLL also says, in
records of their own, what its methods require, promise and change: those are left out of the comparison.)

    check-prover-neutral.py --toolchain DIR --references DIR [--only NAME,...]
"""
import argparse
import pathlib
import re
import subprocess
import sys
import tempfile
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'build'))
from tooling import net10_csc, net10_runtime

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--references', type=pathlib.Path, required=True)
p.add_argument('--compile-timeout', type=float, default=1200,
               help='Seconds allowed for each complete runtime/compiler compile (default: 1200)')
p.add_argument('--only')
a = p.parse_args()
if a.compile_timeout <= 0:
    p.error('--compile-timeout must be positive')
T, R = a.toolchain.resolve(), a.references.resolve()
repo = pathlib.Path(__file__).resolve().parents[1]
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-prover-neutral-'))
runtime = net10_runtime()

# the printer, built with the SDK's C# compiler against the toolchain's Mono.Cecil
dump = work / 'il-dump.dll'
subprocess.run(['dotnet', str(net10_csc()), '-nologo', '-nostdlib+', '-target:exe', '-out:' + str(dump),
                *['-r:' + str(r) for r in sorted(R.glob('*.dll'))], '-r:' + str(T / 'Mono.Cecil.dll'),
                str(repo / 'build/il-dump.cs')], check=True)
(work / 'il-dump.runtimeconfig.json').write_text((T / 'ncc.runtimeconfig.json').read_text())
(work / 'Mono.Cecil.dll').write_bytes((T / 'Mono.Cecil.dll').read_bytes())

parallel = '-parallel' in subprocess.run(['dotnet', str(T / 'ncc.exe'), '-help'], capture_output=True, text=True).stdout
compiler_refs = ['System.Linq', 'System.Collections.Specialized', 'System.ComponentModel.Primitives',
    'System.ComponentModel.TypeConverter', 'System.Diagnostics.Process', 'System.Diagnostics.TraceSource',
    'System.Xml.ReaderWriter', 'System.Xml.XmlDocument', 'System.Xml.XmlSerializer', 'System.Security.Cryptography',
    'System.Reflection.Emit', 'System.Reflection.Emit.ILGeneration', 'System.Reflection.Primitives',
    'System.Runtime.InteropServices']
common = ['-define:NET_4_0', '-define:MODERN_CLR', '-target-references:' + str(T / 'references'), '-no-color',
          '-target:library', '-no-stdmacros', '-macros:' + str(T / 'Nemerle.Macros.dll')]
corpora = {
    'Nemerle': [*sorted(map(str, (repo / 'lib/Nemerle').rglob('*.n'))), *common, '-no-stdlib', '-source-root:' + str(repo / 'lib'),
                *['-r:' + str(runtime / (n + '.dll')) for n in ('System.Xml.ReaderWriter', 'System.Xml.XmlDocument', 'System.Console')]],
    'Nemerle.Compiler': [*sorted(map(str, repo.glob('ncc/Nemerle/Compiler/*.n'))), *common, '-no-stdlib',
                         '-r:' + str(T / 'Nemerle.dll'), '-source-root:' + str(repo / 'ncc'), '-r:' + str(T / 'Nemerle.Platform.dll'),
                         '-r:' + str(T / 'System.CodeDom.dll'), *['-r:' + str(runtime / (n + '.dll')) for n in compiler_refs]],
}

generated = re.compile(r'[\w<>`$@%&|^!=+*/.-]*(?:_N_|d__|<>)[\w<>`$@%&|^!=+*/.-]*')
def normalized(text):
    """The print with the numbers of made-up names taken out, its types in the order of that text, and each type's
    members too (made-up members, such as two local functions of one name in two methods, are ordered by their numbers,
    which typing in parallel gives in another order)."""
    def members(block):
        head, parts, cur = [], [], None
        for line in block.splitlines(keepends=True):
            if line.startswith('  ') and not line.startswith('   '):
                if cur is not None: parts.append(''.join(cur))
                cur = [line]
            elif cur is None: head.append(line)
            else: cur.append(line)
        if cur is not None: parts.append(''.join(cur))
        return ''.join(head) + ''.join(sorted(parts))
    blocks, cur = [], []
    for line in text.splitlines(keepends=True):
        if line.startswith('type ') and cur: blocks.append(''.join(cur)); cur = []
        cur.append(generated.sub(lambda m: re.sub(r'\d+', '#', m.group(0)), line))
    if cur: blocks.append(''.join(cur))
    return ''.join(sorted(members(b) for b in blocks))

def build(name, args, extra, label):
    out = work / label / name; out.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(['dotnet', str(T / 'ncc.exe'), *args, '-out:' + str(out / (name + '.dll')), *extra],
                       cwd=repo, capture_output=True, text=True, timeout=a.compile_timeout)
    if r.returncode: raise SystemExit('FAILED: %s did not compile (%s)\n%s' % (name, label, (r.stdout + r.stderr)[-3000:]))
    printed = subprocess.run(['dotnet', str(dump), str(out / (name + '.dll'))], capture_output=True, text=True, check=True).stdout
    (out / (name + '.txt')).write_text(printed)
    # (the messages, without the build's own paths)
    return printed, (r.stdout + r.stderr).replace(str(out), '<out>')

corpora['pascalfront'] = [str(repo / 'samples/pascal/pascalfront.n'), '-target-references:' + str(T / 'references'), '-no-color',
                          '-target:library', '-r:' + str(T / 'Nemerle.Compiler.dll'), '-r:' + str(T / 'Integrated.Nitra.Runtime.dll')]
# the grammar over that front end, and code whose types are settled late
corpora['pascal'] = [str(repo / 'samples/pascal/pascal.n'), '-target-references:' + str(T / 'references'), '-no-color', '-target:library',
                     '-r:' + str(T / 'Nemerle.Compiler.dll'), '-r:' + str(work / 'off/pascalfront/pascalfront.dll')]
corpora['late'] = [str(work / 'late/late.n'), '-target-references:' + str(T / 'references'), '-no-color', '-target:library']
(work / 'late').mkdir()
(work / 'late/late.n').write_text("""public class E { public N : int; public this(n : int) { N = n } }
One(e : E) : object { (e, null) }
Two(e : E) : object { def p = (e, null); def q : E * E = p; _ = q; p }
Three(e : E) : object { mutable x = null; def p = (e, x); x = e; p }
Four(e : E) : object { def xs = []; def ys : list[E] = xs; _ = ys; _ = e; xs }
public class Tree
{
  public Left : Tree; public Name : string;
  public this(l : Tree, n : string) { Left = l; Name = n }
  public Names() : System.Collections.Generic.IEnumerable[string] { yield Name; when (Left != null) foreach (n in Left.Names()) yield n }
  public Up() : System.Collections.Generic.IEnumerator[Tree] { mutable t = this; while (t != null) { yield t; t = t.Left } }
}
public class Log
{
  public mutable Last : Tree; public mutable Said : System.Action[string];
  public this() {}
  public Catch(t : Tree) : void
  {
    def kept = System.Collections.Generic.List.[Tree]();
    def note(x) { kept.Add(x); Last = x }
    note(t); note(t.Left);
    Said = fun(s) { Last = Tree(t, s); kept.Add(Last) }
  }
  public Again(ts : list[Tree]) : void { foreach (t in ts) { Said = fun(_) { Last = t }; Said("") } }
  static mutable held : Tree;
  static Hold(t : Tree) : void { held = t }
  public Later(n : string) : void { def made = Tree(null, n); Said += fun(_) { Hold(made) }; Said += fun(s) { when (s == made.Name) Hold(made) } }
  public Once(t : Tree) : void { def go(x) { when (x != null) { Last = x; go(x.Left) } } go(t) }
}
Five(b : bool, e : E) : object { if (b) (e, e) else (e, null) }
""")
# (each compiled from a copy of its source root, where the added file can stand beside the sources)
import shutil
roots = {'Nemerle': 'lib', 'Nemerle.Compiler': 'ncc', 'pascalfront': 'samples/pascal', 'pascal': 'samples/pascal', 'late': str(work / 'late')}
claims = {}
for name, root in roots.items():
    if a.only and name not in a.only.split(','): continue
    old, new = str(repo / root), str(work / 'sources' / name)
    shutil.copytree(old, new, ignore=lambda d, names: [n for n in names if not (n.endswith('.n') or pathlib.Path(d, n).is_dir())])
    corpora[name] = [x.replace(old, new) for x in corpora[name]]
    if '-source-root:' + new not in corpora[name]: corpora[name].append('-source-root:' + new)
    # (the same file each time, with the claim or without it)
    claims[name] = pathlib.Path(new, 'claimed_' + name.replace('.', '_') + '.n')
    claims[name].write_text('Clamped(x : int) : int { mutable r = x; when (r > 10) r = 10; r }\n')

def others(text):
    """The print without the added file's types."""
    keep, on = [], True
    for line in text.splitlines(keepends=True):
        if line.startswith('type '): on = 'claimed_' not in line
        if on: keep.append(line)
    return ''.join(keep)

def coded(text):
    """The print without what claims add for the proofs of other programs (kinds `requires', `promise' and `changes' of a method's record)."""
    def record(m):
        kept = [l for l in m.group(2).split('\n') if not l.startswith(('changes\t', 'promise\t', 'requires\t'))]
        return m.group(1) + '\n'.join(kept) + ')]\n' if kept else ''
    return re.sub(r'( *\[Nemerle\.Internal/SummaryAttribute\()(.*?)\)\]\n', record, text, flags=re.S)

import concurrent.futures, difflib
failed = False
for name, args in corpora.items():
    if a.only and name not in a.only.split(','): continue
    order = ['-parallel-'] if parallel else []
    claim = str(claims[name])
    ways = [('off', [*args, claim], ['-nowarn:10015']), ('on', [*args, claim], [])]
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        prints = list(pool.map(lambda w: others(normalized(coded(build(name, w[1], order + w[2], w[0])[0]))), ways))
    with open(claim, 'a') as f: f.write('property { Clamped(x) <= 10 }\n')
    ways.append(('claimed', ways[1][1], []))
    prints.append(others(normalized(coded(build(name, ways[2][1], order, 'claimed')[0]))))
    for (label, _, _), text in list(zip(ways, prints))[1:]:
        if text != prints[0]:
            failed = True
            diff = ''.join(difflib.unified_diff(prints[0].splitlines(True), text.splitlines(True), 'off', label, n=2))
            print('FAIL: %s: the prover changed the code (%s)\n%s' % (name, label, diff[:3000]), flush=True)
        else: print('PASS: %s: the same code with the prover %s (%d lines of IL and metadata)' % (name, label, text.count('\n')), flush=True)
if failed: raise SystemExit('FAILED: looking at a program changes it')
shutil.rmtree(work, ignore_errors=True)
print('The prover changes no code.')
