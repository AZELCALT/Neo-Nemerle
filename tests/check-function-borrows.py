#!/usr/bin/env python3
"""Borrow rules on function types: `(x[Reader]:File) -> int' lends the argument, and only a function that keeps to the
rule goes there."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-function-borrows-'))
print('Function borrow checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''rule Owner { owned; }
rule Reader { shared; }
rule Writer { exclusive; }
class File : System.IDisposable { public mutable N:int=1; public Read(n:int):int { N+n } public Dispose():void { System.Console.WriteLine("closed"); } }
W(x:object):void { System.Console.WriteLine(x) }
'''
O = 'let file[Owner]:File=File(); '
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('lambda','Run(f:(x[Reader]:File)->int):int { '+O+'f(file)+file.Read(2) } W(Run(x=>x.N+1));','closed|5'),
    ('lambda-keeps','mutable saved:File=null; Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(x=>{ saved=x; 0 }));','!error'),
    ('lambda-written','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(fun(x[Reader]:File) { x.N+1 }));','closed|2'),
    ('def-written','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } def g=fun(x[Reader]:File) { x.N+1 }; W(Run(g));','closed|2'),
    ('local-function','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } C():int { def g(x[Reader]:File):int { x.N+3 } Run(g) } W(C());','closed|4'),
    ('local-call','C():int { '+O+'def g(x[Reader]:File):int { x.N+3 } g(file)+g(file) } W(C());','closed|8'),
    ('local-call-keeps','mutable saved:File=null; C():int { '+O+'def g(x[Reader]:File):int { saved=x; 0 } g(file) } W(C());','!error'),
    ('method-group','Use(x[Reader]:File):int { x.N+5 } Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(Use));','!direct checked call'),
    ('method-group-plain','Use(x:File):int { x.N+5 } Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(Use));','!error'),
    ('plain-value','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } Run2(g:File->int):int { Run(g) } W(Run2(x=>x.N+1));','!error'),
    ('writer','Run(f:(x[Writer]:File)->void):int { '+O+'f(file); file.N } W(Run(x=>{ x.N=7 }));','closed|7'),
    ('writer-to-reader','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(fun(x[Writer]:File) { x.N=9; 0 }));','!error'),
    ('reader-to-writer','Run(f:(x[Writer]:File)->int):int { '+O+'f(file) } W(Run(fun(x[Reader]:File) { x.N }));','closed|1'),
    ('writer-to-plain','Run(f:File->int):int { f(File()) } W(Run(fun(x[Writer]:File) { x.N=9; 0 }));','!error'),
    ('reader-to-plain','Run(f:File->int):int { f(File()) } W(Run(fun(x[Reader]:File) { x.N+1 }));','2'),
    ('two-parameters','Run(f:(x[Reader]:File, n:int)->int):int { '+O+'f(file,10) } W(Run((x,n)=>x.N+n));','closed|11'),
    ('owned-lambda','Run(f:(x[Owner]:File)->void):void { f(File()) } Run(x=>W(x.N));','1|closed'),
    ('not-a-rule','Run(f:(x[int]:File)->int):int { 0 } W(1);','!ownership rule'),
    ('stored','Run(f:(x[Reader]:File)->int):int { def g:(x[Reader]:File)->int=f; '+O+'g(file) } W(Run(x=>x.N+1));','closed|2'),
    ('returned','Make():(x[Reader]:File)->int { fun(x[Reader]:File) { x.N+4 } } Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(Make()));','closed|5'),
    ('call-while-writer','Run(f:(x[Reader]:File)->int):int { '+O+'let w[Writer]:File=file; f(file)+w.N } W(Run(x=>x.N+1));','!error'),
    ('async-lambda','Run(f:(x[Reader]:File)->System.Threading.Tasks.Task[int]):int { '+O+'f(file).Result } W(Run(async x=>{ await System.Threading.Tasks.Task.Delay(1); x.N+1 }));','!error'),
    # (a closure bound to a local holds the borrow it captures while it is used)
    ('capture-in-inner','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(x=>{ def h=()=>x.N+1; h() }));','closed|2'),
    ('capture-in-inner-escape','module K { public mutable Keep : void -> int; } Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } W(Run(x=>{ def h=()=>x.N+1; K.Keep=h; 0 }));','!error'),
    ('plain-untouched','Run(f:File->int):int { f(File()) } W(Run(x=>x.N+1));','2'),
    ('returned-bare','Make():(x[Reader]:File)->int { x=>x.N+4 } W(1);','!say the rule'),
    ('field-of-functions','class Box { public F:(x[Reader]:File)->int; public this(f:(x[Reader]:File)->int) { F=f; } } Run(b:Box):int { '+O+'b.F(file) } W(Run(Box(x=>x.N+2)));','closed|3'),
    ('list-of-functions','Run(fs:list[(x[Reader]:File)->int]):int { '+O+'mutable total=0; foreach(f in fs) total+=f(file); total } W(Run([x=>x.N, x=>x.N+1]));','closed|3'),
    ('list-callback-keeps-borrow','mutable saved:File=null; Run(fs:list[(x[Reader]:File)->int]):int { '+O+'fs.Head(file) } W(Run([x=>{ saved=x; 0 }]));','!cannot escape'),
    ('message-shows-rules','Run(f:(x[Reader]:File)->int):int { 0 } Run2(g:File->int):int { Run(g) } W(1);','!(_[Reader] : main.File) -> int'),
    ('generic-apply','Apply[T](f:(x[Reader]:T)->int, v:T):int { 0 } W(1);','1'),
    ('interface-plain-impl-rules','interface I { Visit(f:File->int):int; } class V : I { public Visit(f:(x[Reader]:File)->int):int { '+O+'f(file) } } W(1);','!error'),
    ('interface-rules-impl-plain','interface I { Visit(f:(x[Reader]:File)->int):int; } class V : I { public Visit(f:File->int):int { f(File()) } } W((V() : I).Visit(x=>x.N));','1'),
    ('override-rules','abstract class B { public abstract Visit(f:(x[Reader]:File)->int):int; } class V : B { public override Visit(f:(x[Reader]:File)->int):int { '+O+'f(file) } } W((V() : B).Visit(x=>x.N+1));','closed|2'),
    ('array-of-functions','Run(fs:array[(x[Reader]:File)->int]):int { '+O+'mutable total=0; foreach(f in fs) total+=f(file); total } W(Run(array[x=>x.N, x=>x.N+1]));','closed|3'),
    ('conditional','Run(f:(x[Reader]:File)->int):int { '+O+'f(file) } mutable saved:File=null; W(Run(if(System.DateTime.Now.Year>0) x=>x.N else x=>{ saved=x; 0 }));','!error'),
    ('tuple-type','Run(f:(x[Reader]:File, y[Reader]:File)->int):int { let a[Owner]:File=File(); let b[Owner]:File=File(); f(a,b) } W(Run((x,y)=>x.N+y.N));','closed|closed|2'),
    ('same-twice','Run(f:(x[Reader]:File, y[Writer]:File)->int):int { '+O+'f(file,file) } W(1);','!error'),
    ('old-type-forms','Run(f:int*int->int, g:void->int):int { f(1,2)+g() } W(Run((a,b)=>a+b,()=>4));','7'),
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

# The rules cross a library boundary: the consumer does not see the library's source.
if not a.case or 'library' in a.case:
    library, dll = work / 'held.n', work / 'held.dll'
    library.write_text('''public rule Reader { shared; }
public rule Writer { exclusive; }
rule Owner { owned; }
public class File : System.IDisposable { public mutable N:int=1; public Dispose():void { System.Console.WriteLine("closed"); } }
public Run(f:(x[Reader]:File)->int):int { let file[Owner]:File=File(); f(file) }
public Change(f:(x[Writer]:File)->void):int { let file[Owner]:File=File(); f(file); file.N }
public interface IVisit { Visit(f:(x[Reader]:File)->int):int; }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.dll'
    for name, source, want in [
        ('library-lambda', 'System.Console.WriteLine(Run(x=>x.N+1));', 'closed|2'),
        ('library-keeps', 'mutable saved:File=null; System.Console.WriteLine(Run(x=>{ saved=x; 0 }));', '!cannot escape'),
        ('library-writer', 'System.Console.WriteLine(Change(x=>{ x.N=5 }));', 'closed|5'),
        ('library-writer-to-reader', 'System.Console.WriteLine(Run(fun(x[Writer]:File) { x.N=5; 0 }));', '!lends it as shared'),
        ('library-plain-value', 'Go(g:File->int):int { Run(g) } System.Console.WriteLine(Go(x=>x.N));', '!can keep its parameter 1'),
        ('library-implements', 'rule Own { owned; } class V : IVisit { public Visit(f:(x[Reader]:File)->int):int { let file[Own]:File=File(); f(file) } } System.Console.WriteLine(V().Visit(x=>x.N+2));', 'closed|3'),
    ]:
        main = work / 'use.n'
        main.write_text('using held;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
