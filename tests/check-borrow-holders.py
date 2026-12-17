#!/usr/bin/env python3
"""Types that store a borrow: `struct LineReader[x] { file : File[x]; }', `Open(f:File[x]):LineReader[x]'. A holder stays in
the function that has it, and while it lives what it borrows there is read-only; the borrow fields are set in its
constructors from parameters borrowed as they are. Classic generics keep their meaning."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-borrow-holders-'))
print('Borrow holder checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''W(x:object):void { System.Console.WriteLine(x) }
'''
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('holder','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); r.line+f.N } def f=File(); f.N=41; W(Use(f)+1);','42'),
    ('holder-close-while-borrowed','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); f.Close(); r.line } W(1);','!is borrowed by `r\' until its last use'),
    ('holder-close-after-last-use','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); def n=r.Next(); f.Close(); n } def f=File(); f.N=41; W(Use(f));','42'),
    ('holder-write-while-borrowed','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); f.N=3; r.line } W(1);','!is borrowed by `r\''),
    ('holder-read-while-borrowed','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); def n=f.Read(); n+r.Next() } def f=File(); f.N=20; W(Use(f));','41'),
    ('holder-own-field','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { mutable r=Open(f); r.line=40; r.Next() } def f=File(); f.N=1; W(Use(f));','42'),
    ('holder-in-loop','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); mutable i=0; mutable s=0; while(i<3) { s+=r.Next(); i++; } s } def f=File(); W(Use(f));','6'),
    ('holder-loop-close','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def r=Open(f); mutable i=0; mutable s=0; while(i<3) { s+=r.Next(); f.Close(); i++; } s } W(1);','!is borrowed by `r\''),
    ('holder-alias','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):int { def g=f; def r=Open(f); g.Close(); r.line } W(1);','!is borrowed by `r\''),
    ('holder-escape-return','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Make(f:File):LineReader[x] { Open(f) } W(1);','!cannot be returned'),
    ('holder-return-labelled','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Again(f:File[x]):LineReader[x] { Open(f) } Use(f:File):int { def r=Again(f); r.Next() } def f=File(); f.N=41; W(Use(f));','42'),
    ('holder-escape-field','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } class Keep { public static mutable last : object; } Use(f:File):void { def r=Open(f); Keep.last=r; } W(1);','!cannot be stored here'),
    ('holder-escape-closure','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use(f:File):(void->int) { def r=Open(f); fun() { r.line } } W(1);','!cannot be captured by a closure'),
    ('holder-escape-call','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Show(o:object):void { _=o; } Use(f:File):void { def r=Open(f); Show(r); } W(1);','!its parameter names no borrow'),
    ('holder-pass-to-borrowing','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Peek(r:LineReader[x]):int { r.line } Use(f:File):int { def r=Open(f); Peek(r) } def f=File(); W(Use(f));','0'),
    ('borrowed-param-read-only','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } Poke(f:File[x]):void { f.Close(); } W(1);','!read-only'),
    ('borrowed-param-field-write','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } Poke(f:File[x]):void { f.N=1; } W(1);','!read-only'),
    ('borrowed-param-escape','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } class Keep { public static mutable last : File; } Keep2(f:File[x]):void { Keep.last=f; } W(1);','!cannot be stored here'),
    ('holder-field-set-outside-ctor','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct H[x] { public mutable file : File[x]; public this(file:File[x]) { this.file=file; } public Swap(g:File[x]):void { file=g; } } W(1);','!a borrow field is set in a constructor'),
    ('holder-field-from-plain','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct H[x] { public file : File[x]; public this(file:File) { this.file=file; } } W(1);','!a borrow field is set in a constructor'),
    ('holder-method-writes-borrow','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct H[x] { public file : File[x]; public this(file:File[x]) { this.file=file; } public Shut():void { file.Close(); } } W(1);','!read-only'),
    ('holder-method-leaks-field','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } class Keep { public static mutable last : File; } struct H[x] { public file : File[x]; public this(file:File[x]) { this.file=file; } public Leak():void { Keep.last=file; } } W(1);','!cannot be stored here'),
    ('holder-class','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } class Reader[x] { public file : File[x]; public mutable count : int; public this(file:File[x]) { this.file=file; } public Next():int { count++; file.Read()+count } } Use(f:File):int { def r=Reader(f); _=r.Next(); r.Next() } def f=File(); f.N=40; W(Use(f));','42'),
    ('holder-nested','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } struct Outer[x] { public inner : LineReader[x]; public this(inner:LineReader[x]) { this.inner=inner; } } Use(f:File):int { def o=Outer(Open(f)); f.Close(); o.inner.line } W(1);','!is borrowed by `o\''),
    ('classic-generic','class Box[x] { public items : list[x]; public this(i:list[x]) { items=i; } } def b=Box([1,2]); W(b.items.Length);','2'),
    ('classic-typo','Foo(a:list[strng]):int { a.Length } W(1);','!unbound type name'),
    ('holder-fresh','class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } } struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x], line:int) { this.file=file; this.line=line; } public Next():int { line++; file.Read()+line } } Open(f:File[x]):LineReader[x] { LineReader(f, 0) } Use():int { def r=Open(File()); r.Next() } W(Use());','1'),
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


# A library's holders and borrowing functions keep their borrows: the consumer does not see their source.
if not a.case or 'library' in a.case:
    library, dll = work / 'holders.n', work / 'holders.dll'
    library.write_text('''public class File { public mutable N:int; public Close():void { N=0 } public Read():int { N } }
public struct LineReader[x] { public file : File[x]; public mutable line : int; public this(file:File[x]) { this.file=file; } public Next():int { line++; file.Read()+line } }
public Open(f:File[x]):LineReader[x] { LineReader(f) }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.exe'
    for name, source, want in [
        ('library-holder', 'Use(f:File):int { def r=Open(f); r.Next() } def f=File(); f.N=41; System.Console.WriteLine(Use(f));', '42'),
        ('library-close-while-borrowed', 'Use(f:File):int { def r=Open(f); f.Close(); r.Next() } System.Console.WriteLine(1);', '!is borrowed by `r\''),
        ('library-constructor', 'Use(f:File):int { def r=LineReader(f); f.Close(); r.Next() } System.Console.WriteLine(1);', '!is borrowed by `r\''),
        ('library-escape', 'Make(f:File):object { def r=Open(f); r } System.Console.WriteLine(1);', '!cannot be returned'),
        ('library-field-read-only', 'Use(f:File):void { def r=Open(f); r.file.Close(); } System.Console.WriteLine(1);', '!read-only'),
    ]:
        main = work / 'use.n'
        main.write_text('using holders;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
