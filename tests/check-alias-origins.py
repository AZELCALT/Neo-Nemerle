#!/usr/bin/env python3
"""Aliases of borrowed objects. A field, a local or a result may refer to a borrowed object by another name (`h.file'
after `h.file = f', `Holder(f)', `h.Set(f)', `h.Get()'); a change through it while the borrow lives is an error. A
method's summary says what it stores where, what it returns, and which of its arguments' paths it changes while it
borrows another; its callers keep those apart, and libraries keep the summaries. Aliases themselves stay allowed."""

import argparse
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--case', action='append', default=[], help='run only the named cases')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-alias-origins-'))
print('Alias origin checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''W(x:object):void { System.Console.WriteLine(x) }
'''
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('field-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(); h.file=f; def r=Open(f); h.file.Close(); r.Next() } W(1);','!may change `f\' by another name'),
    ('ctor-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(f); def r=Open(f); h.file.Close(); r.Next() } W(1);','!may change `f\' by another name'),
    ('setter-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(); h.Set(f); def r=Open(f); h.file.Close(); r.Next() } W(1);','!may change `f\' by another name'),
    ('getter-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(f); def g=h.Get(); def r=Open(f); g.Close(); r.Next() } W(1);','!may change `f\' by another name'),
    ('field-write-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(f); def r=Open(f); h.file.N=3; r.Next() } W(1);','!may change `f\' by another name'),
    ('alias-after-last-use','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(f); def r=Open(f); def n=r.Next(); h.file.Close(); n } def f=File(); f.N=41; W(Use(f));','42'),
    ('no-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(f:File):int { def h=Holder(File()); def r=Open(f); h.file.Close(); r.Next() } def f=File(); f.N=41; W(Use(f));','42'),
    ('call-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() } Run():void { def f=File(); def h=Holder(f); W(Use(h, f)); } Run();','!`Use\' changes `h.file\' while it borrows `f\''),
    ('call-no-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() } Run():void { def f=File(); f.N=41; def h=Holder(File()); W(Use(h, f)); } Run();','42'),
    ('call-alias-forward','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Run():void { def f=File(); def h=Holder(f); W(Use(h, f)); } Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() } Run();','!`Use\' changes `h.file\' while it borrows `f\''),
    ('call-alias-through','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() } Wrap(h:Holder, f:File):int { Use(h, f) } Run():void { def f=File(); def h=Holder(f); W(Wrap(h, f)); } Run();','!`Wrap\' changes `h.file\' while it borrows `f\''),
    ('call-alias-setter','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f) } class Holder { public mutable file : File; public this() {} public this(f:File) { file=f; } public Set(f:File):void { file=f; } public Get():File { file } } Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() } Run():void { def f=File(); def h=Holder(); h.Set(f); W(Use(h, f)); } Run();','!`Use\' changes `h.file\' while it borrows `f\''),
    ('classic-fields','class Node { public mutable next : Node; public mutable v : int; } def a=Node(); def b=Node(); a.next=b; b.v=42; a.next.v+=0; W(a.next.v);','42'),
]

def ncc(path, out, *extra):
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(out), '-launcher-',
                        '-target-references:' + str(tc / 'references'), '-no-color', *extra],
                       capture_output=True, text=True, timeout=180)
    return r.returncode, r.stdout + r.stderr


def check(name, want, code, text, out):
    assert 'internal compiler error' not in text.lower(), (name, text)
    if want.startswith('!'):
        assert code != 0 and want[1:] in text, (name, want, text)
    else:
        assert code == 0, (name, text)
        out.with_suffix('.runtimeconfig.json').write_text((tc / 'ncc.runtimeconfig.json').read_text())
        r = subprocess.run(['dotnet', str(out)], capture_output=True, text=True, timeout=60)
        got = r.stdout.strip().replace('\n', '|')
        assert got == want, (name, want, got, r.stderr)


for name, source, want in CASES:
    if a.case and name not in a.case: continue
    main, out = work / 'main.n', work / 'main.dll'
    main.write_text(PRE + source + '\n')
    code, text = ncc(main, out)
    check(name, want, code, text, out)
    print('PASS:', name, flush=True)
    if (tc / 'nscript.exe').exists():
        script = work / 'main.ns'
        script.write_text(main.read_text())
        r = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'], capture_output=True, text=True, timeout=180)
        if want.startswith('!'): assert r.returncode != 0 and want[1:] in r.stdout + r.stderr, (name, 'script', r.stdout + r.stderr)
        else: assert r.stdout.strip().replace('\n', '|') == want, (name, 'script', r.stdout, r.stderr)
        print('PASS:', name, 'as script', flush=True)


# A library's summaries: what its constructors and methods store, and what its methods keep apart.
if not a.case or 'library' in a.case:
    library, dll = work / 'holders.n', work / 'holders.dll'
    library.write_text('''public class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } }
public struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } }
public Open(f:File[x]):LineReader[x] { LineReader(f) }
public class Holder { public mutable file : File; public this(f:File) { file=f; } public Set(f:File):void { file=f; } }
public Use(h:Holder, f:File):int { def r=Open(f); h.file.Close(); r.Next() }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.exe'
    for name, source, want in [
        ('library-ctor-alias', 'Run(f:File):int { def h=Holder(f); def r=Open(f); h.file.Close(); r.Next() } System.Console.WriteLine(1);', '!may change `f\' by another name'),
        ('library-setter-alias', 'Run(f:File):int { def h=Holder(File()); h.Set(f); def r=Open(f); h.file.Close(); r.Next() } System.Console.WriteLine(1);', '!may change `f\' by another name'),
        ('library-call-alias', 'Run():void { def f=File(); def h=Holder(f); System.Console.WriteLine(Use(h, f)); } Run();', '!`Use\' changes `h.file\' while it borrows `f\''),
        ('library-call-no-alias', 'Run():void { def f=File(); f.N=41; def h=Holder(File()); System.Console.WriteLine(Use(h, f)); } Run();', '42'),
    ]:
        main = work / 'use.n'
        main.write_text('using holders;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
