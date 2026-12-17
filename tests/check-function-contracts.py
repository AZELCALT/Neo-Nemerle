#!/usr/bin/env python3
"""Function types that carry a whole contract, written like a declaration without a name or body:
`fun(x[Owner] : File) : int -> [x] \\ IO'. A call through such a value lends or gives away each argument by its rule,
its result borrows the parameters `-> [...]' names, and its effect is bounded. A lambda takes the contract from where it
goes. The classic `int -> int' and `(x[Reader] : File) -> int' forms keep their meaning."""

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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-function-contracts-'))
print('Function contract checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''W(x:object):void { System.Console.WriteLine(x) }
'''
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('owner-lambda','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file) } W(Run(x => x.N+41));','closed|42'),
    ('owner-lambda-written','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file) } W(Run(fun(x[Owner]:File) { x.N+41 }));','closed|42'),
    ('owner-used-after','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); _=f(file); file.N } W(1);','!moved'),
    ('owner-twice','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file)+f(file) } W(1);','!moved'),
    ('owner-borrow-arg','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int, g[Reader]:File):int { f(g) } W(1);','!a borrow cannot transfer ownership'),
    ('owner-fresh-arg','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Owner]:File)->int):int { f(File()) } W(Run(x => x.N+41));','closed|42'),
    ('owner-reader-fn','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Look(x[Reader]:File):int { x.N } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file) } W(Run(Look));','!lends it as owned'),
    ('owner-keep-moves-on','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Keep(x[Owner]:File):int { x.N+41 } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file) } W(Run(x => Keep(x)));','closed|42'),
    ('owner-local-fn','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run():int { def take(x[Owner]:File):int { x.N+41 } let file[Owner]:File=File(); take(file) } W(Run());','closed|42'),
    ('reader-still','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f:(x[Reader]:File)->int):int { let file[Owner]:File=File(); f(file)+file.N } W(Run(x => x.N+40));','closed|42'),
    ('owner-plain-method','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Plain(x:File):int { x.N } Run(f:(x[Owner]:File)->int):int { let file[Owner]:File=File(); f(file) } W(Run(Plain));','!gives its argument 1 away'),
    ('fun-type','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(x[Owner] : File) : int):int { let file[Owner]:File=File(); f(file) } W(Run(x => x.N+41));','closed|42'),
    ('fun-type-effect','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(x[Reader] : File) : int \\ State):int { let file[Owner]:File=File(); f(file)+file.N } W(Run(x => x.N+40));','closed|42'),
    ('fun-type-effect-io','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(x[Reader] : File) : int \\ State):int { let file[Owner]:File=File(); f(file) } W(Run(x => { System.Console.WriteLine("io"); x.N }));','!does not satisfy the required effect'),
    ('fun-type-two','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(a[Reader] : File, n : int) : int):int { let file[Owner]:File=File(); f(file, 40)+file.N } W(Run((x, n) => x.N+n));','closed|42'),
    ('fun-type-void','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(x[Reader] : File)):void { let file[Owner]:File=File(); f(file) } Run(x => W(x.N+41));','42|closed'),
    ('fun-lambda-unchanged','Run():int { def g = fun (x : int) : int { x + 1 }; g(41) } W(Run());','42'),
    ('fun-lambda-arg-unchanged','Ap(f : int -> int):int { f(41) } W(Ap(fun (x : int) { x + 1 }));','42'),
    ('fun-type-nested','rule Owner { owned; } rule Reader { shared; } class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } } Run(f : fun(g : fun(x[Reader] : File) : int) : int):int { f(x => x.N+41) } Use(g : fun(x[Reader] : File) : int):int { let file[Owner]:File=File(); g(file) } W(Run(Use));','closed|42'),
    ('origins-ok','rule Owner { owned; } rule Reader { shared; } class File { public mutable N:int=1; } Run(f : fun(a[Reader] : File, b[Reader] : File) : File -> [a]):int { let x[Owner]:File=File(); x.N=42; let y[Owner]:File=File(); let r[Reader]:File=f(x, y); y.N=3; r.N } W(Run((a, b) => a));','42'),
    ('origins-keeps','rule Owner { owned; } rule Reader { shared; } class File { public mutable N:int=1; } Run(f : fun(a[Reader] : File, b[Reader] : File) : File -> [a]):int { let x[Owner]:File=File(); let y[Owner]:File=File(); let r[Reader]:File=f(x, y); x.N=3; r.N } W(1);','!a shared borrow is still active'),
    ('origins-unknown-name','rule Owner { owned; } rule Reader { shared; } class File { public mutable N:int=1; } Run(f : fun(a[Reader] : File) : File -> [z]):int { 1 } W(1);','!`z\' is not a parameter'),
    ('origins-not-shared','rule Owner { owned; } rule Reader { shared; } class File { public mutable N:int=1; } Run(f : fun(a : File) : File -> [a]):int { 1 } W(1);','!lent as shared'),
    ('origins-lambda-wrong','rule Owner { owned; } rule Reader { shared; } class File { public mutable N:int=1; } Run(f : fun(a[Reader] : File, b[Reader] : File) : File -> [a]):int { 1 } W(Run((a, b) => b));','!does not name'),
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


# A library's function types keep their contracts.
if not a.case or 'library' in a.case:
    library, dll = work / 'contracts.n', work / 'contracts.dll'
    library.write_text('''public rule Owner { owned; }
public rule Reader { shared; }
public class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } }
public Give(f : fun(x[Owner] : File) : int):int { let file[Owner]:File=File(); f(file) }
public Pick(f : fun(a[Reader] : File, b[Reader] : File) : File -> [a]):int { let x[Owner]:File=File(); x.N=42; let y[Owner]:File=File(); let r[Reader]:File=f(x, y); y.N=3; r.N }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.exe'
    for name, source, want in [
        ('library-owner', 'System.Console.WriteLine(Give(x => x.N+41));', 'closed|42'),
        ('library-owner-plain', 'Plain(x:File):int { x.N } System.Console.WriteLine(Give(Plain));', '!gives its argument 1 away'),
        ('library-origins', 'System.Console.WriteLine(Pick((a, b) => a));', 'closed|closed|42'),
        ('library-origins-wrong', 'System.Console.WriteLine(Pick((a, b) => b));', '!does not name'),
    ]:
        main = work / 'use.n'
        main.write_text('using contracts;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
