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
    # what a call changes: its own code, and everything it may run
    ('calls-getter-writes','class File { public mutable N:int; public Next : int { get { N=N+1; N } } }  P(f:File[x]):void { _=f.Next; } P(File()); W(1);','!read-only'),
    ('calls-tostring-writes','class File { public mutable N:int; public override ToString():string { N=N+1; "" } }  P(f:File[x]):void { _=f.ToString(); } P(File()); W(1);','!read-only'),
    ('calls-equals-writes','class File { public mutable N:int; public override Equals(o:object):bool { N=1; o==null } public override GetHashCode():int { 1 } }  P(f:File[x]):void { _=f.Equals(null); } P(File()); W(1);','!read-only'),
    ('calls-override-writes','class File { public mutable N:int; public virtual Look():int { N } } class Sub : File { public override Look():int { N=N+1; N } } P(f:File[x]):void { _=f.Look(); } P(Sub()); W(1);','!read-only'),
    ('calls-override-of-override','class File { public mutable N:int; public virtual Look():int { N } } class Sub : File { public override Look():int { N+1 } } class Low : Sub { public override Look():int { N=N+1; N } } P(f:File[x]):void { _=f.Look(); } P(Low()); W(1);','!read-only'),
    ('calls-interface-writes','interface I { Look():int; } class File : I { public mutable N:int; public Look():int { N=N+1; N } } P(f:I[x]):void { _=f.Look(); } P(File()); W(1);','!read-only'),
    ('calls-interface-reads','interface I { Look():int; } class File : I { public mutable N:int; public Look():int { N } } P(f:I[x]):void { _=f.Look(); } P(File()); W(1);','1'),
    ('calls-abstract-getter','public abstract class Shape { public abstract Area:int { get; } } class Sq : Shape { public mutable N:int; public override Area:int { get { N=N+1; N } } } P(f:Shape[x]):void { _=f.Area; } P(Sq()); W(1);','!read-only'),
    ('calls-abstract-getter-reads','public abstract class Shape { public abstract Area:int { get; } } class Sq : Shape { public mutable N:int; public override Area:int { get { N+1 } } } P(f:Shape[x]):void { _=f.Area; } P(Sq()); W(1);','1'),
    ('calls-generic-over','interface I[T] { Look(t:T):int; } class Sub : I[int] { public mutable N:int; public Look(t:int):int { N=t; N } } class K { public I:I[int]=Sub(); public Go():int { I.Look(2) } } P(f:K[x]):void { _=f.Go(); } P(K()); W(1);','!read-only'),
    ('calls-recursive-writes','class File { public mutable N:int; public A(n:int):int { if(n==0) B(n) else A(n-1) } public B(n:int):int { if(n>5) A(n) else { N=1; n } } }  P(f:File[x]):void { _=f.A(2); } P(File()); W(1);','!read-only'),
    ('calls-recursive-reads','class File { public mutable N:int; public A(n:int):int { if(n==0) N else A(n-1) } }  P(f:File[x]):void { _=f.A(2); } P(File()); W(1);','1'),
    ('calls-closure-writes','class File { public mutable N:int; public A():int { def g() { N=3 } g(); N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-closure-local','class File { public mutable N:int; public A():int { mutable s=0; def g(i) { s=s+i } g(1); g(N); s } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-closure-given','class File { public mutable N:int; public A():int { mutable s=0; [1,2].Iter(i => s=s+i); s+N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-closure-given-writes','class File { public mutable N:int; public A():int { [1,2].Iter(i => N=N+i); N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-local-recursive','class File { public mutable N:int; public A():int { def g(i) { if (i > 3) g(i-1) else i } g(1) + g(N) } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-local-in-other','class File { public mutable N:int; public A():int { Tool.Of(3) + N } } module Tool { public Of(n:int):int { def g(i) { if (i > 3) g(i-1) else i } g(n) + g(1) } } P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-local-array','class File { public mutable N:int; public A():int { def a=array(3); a[0]=N; a[0] } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-new-object','class File { public mutable N:int; public A():int { def o=File(); o.N=5; o.N+N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-new-holds-it','class File { public mutable N:int; public A():int { def b=Box(this); b.F.N=5; N } } class Box { public F:File; public this(f:File) { F=f } } P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-struct-local','struct Pt { public mutable X:int; } class File { public mutable N:int; public A():int { mutable p=Pt(); p.X=N; p.X } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-struct-self','struct Pt { public mutable X:int; public Up():void { X=X+1 } } class File { public mutable N:int; public mutable At:Pt; public A():int { At.Up(); N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-list-field','class File { public mutable N:int; public L:System.Collections.Generic.List[int]=System.Collections.Generic.List(); public A():int { L.Add(1); N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-array-field','class File { public mutable N:int; public L:array[int]=array(3); public A():int { L[0]=1; N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','!read-only'),
    ('calls-library-list','class File { public mutable N:int; public A():int { def l=System.Collections.Generic.List.[int](); l.Add(N); l.Count } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
    ('calls-other-static','module Count { public mutable n:int; } class File { public mutable N:int; public A():int { Count.n=Count.n+1; N } }  P(f:File[x]):void { _=f.A(); } P(File()); W(1);','1'),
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

# A file with a borrow is looked at again when code it relies on changes in another file, or a new file overrides it.
if not a.case or 'incremental' in a.case:
    parts = work / 'parts'; parts.mkdir(); shutil.copy(tc / 'Nemerle.dll', parts)
    out = parts / 'use.exe'
    def step(name, want, **files):
        for file, text in files.items(): (parts / (file + '.n')).write_text(text + '\n')
        sources = [str(f) for f in sorted(parts.glob('*.n')) if f.name != 'main.n']
        code, text = ncc(parts / 'main.n', out, *sources, '-incremental:' + str(parts / 'state'))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
    step('incremental', '1', store='public class File { public mutable N:int; public virtual Read():int { helper.Same(N) } }',
         helper='public Same(n:int):int { n }\npublic mutable last:store.File;',
         look='using store;\npublic Look(f:File[x]):int { f.Read() }',
         main='using store;\nusing look;\ndef f=File(); f.N=1;\nSystem.Console.WriteLine(Look(f));')
    step('incremental-helper-writes', '!read-only', helper='public Same(n:int):int { when(last!=null) last.N=n; n }\npublic mutable last:store.File;')
    step('incremental-mended', '1', helper='public Same(n:int):int { n }\npublic mutable last:store.File;')
    step('incremental-override-writes', '!read-only', sub='public class Sub : store.File { public override Read():int { N=N+1; N } }')
    step('incremental-override-mended', '1', sub='public class Sub : store.File { public override Read():int { N+1 } }')
