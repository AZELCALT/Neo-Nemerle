#!/usr/bin/env python3
"""Owned values held while an effect is performed, and the handlers that take them with `resume[Owner]'."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-effect-ownership-'))
print('Effect ownership checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''rule Owner { owned; }
rule Reader { shared; }
effect Ask { def ask():int; def tell(n:int):void; }
effect One { def one():int; }
class File : System.IDisposable { name:string; public this(n:string) {name=n;} public Read(n:int):int { W(name+" read"); n } public Dispose():void { W(name+" closed"); } }
W(x:object):void { System.Console.WriteLine(x) }
Inner():int { perform One.one() }
Work():int { let file[Owner]:File=File("a"); def n=perform One.one(); file.Read(n) }
'''
F = 'let file[Owner]:File=File("a"); '
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('once','W(handle {Work()} with {One.one(resume[Owner])=>resume(42)});','a read|a closed|42'),
    ('never','W(handle {Work()} with {One.one(resume[Owner])=>0});','a closed|0'),
    ('throws','try { W(handle {Work()} with {One.one(resume[Owner])=>throw System.Exception("x")}); } catch { | e => W(e.Message) }','a closed|x'),
    ('twice','W(handle {Work()} with {One.one(resume[Owner])=>resume(1)+resume(2)});','!already used'),
    ('plain','W(handle {Work()} with {One.one(resume)=>resume(42)});','!plain `resume'),
    ('plain-direct','G():int { handle { '+F+'def n=perform One.one(); file.Read(n) } with {One.one(resume)=>resume(1)} } W(G());','!plain `resume'),
    ('direct','G():int { handle { '+F+'def n=perform One.one(); file.Read(n) } with {One.one(resume[Owner])=>resume(1)} } W(G());','a read|a closed|1'),
    ('branches','W(handle {Work()} with {One.one(resume[Owner])=>if(System.DateTime.Now.Year>2000) resume(1) else resume(2)});','a read|a closed|1'),
    ('match','W(handle {Work()} with {One.one(resume[Owner])=>match(3) { | 1 => resume(1) | 3 => resume(3) | _ => 0 }});','a read|a closed|3'),
    ('branch-then','W(handle {Work()} with {One.one(resume[Owner])=>{def a=if(System.DateTime.Now.Year>2000) resume(1) else 0; a+resume(2)}});','!already used'),
    ('loop','W(handle {Work()} with {One.one(resume[Owner])=>{mutable s=0; foreach(i in [1,2]) s+=resume(i); s}});','!loop or a function'),
    ('kept','mutable saved:int->int=x=>x; W(handle {Work()} with {One.one(resume[Owner])=>{saved=resume; 0}});','!can only be called'),
    ('plain-twice-free','W(handle {Inner()} with {One.one(resume)=>resume(1)+resume(2)});','3'),
    ('caller-holds','C():int { '+F+'def n=Inner(); file.Read(n) } W(handle {C()} with {One.one(resume[Owner])=>resume(42)});','a read|a closed|42'),
    ('caller-holds-plain','C():int { '+F+'def n=Inner(); file.Read(n) } W(handle {C()} with {One.one(resume)=>resume(42)});','!plain `resume'),
    ('deep-plain','C():int { Work() } D():int { C()+1 } W(handle {D()} with {One.one(resume)=>resume(42)});','!plain `resume'),
    ('given-away','Take(f[Owner]:File):int { f.Read(1) } C():int { '+F+'def a=Take(file); a+perform One.one() } W(handle {C()} with {One.one(resume)=>resume(1)+resume(2)});','a read|a closed|5'),
    ('nested-inner-plain','W(handle { handle {Work()} with {One.one(resume)=>resume(1)} } with {One.one(resume[Owner])=>resume(2)});','!plain `resume'),
    ('nested-inner-owned','W(handle { handle {Work()} with {One.one(resume[Owner])=>resume(1)} } with {One.one(resume)=>resume(2)});','a read|a closed|1'),
    ('clause-holds','C():int { handle { perform One.one()+perform Ask.ask() } with { One.one(resume) => { '+F+'def r=resume(1); file.Read(r) } } } W(handle {C()} with {Ask.ask(resume)=>resume(5)+resume(6); Ask.tell(n,resume)=>resume()});','!plain `resume'),
    ('clause-holds-owned','C():int { handle { perform One.one()+perform Ask.ask() } with { One.one(resume) => { '+F+'def r=resume(1); file.Read(r) } } } W(handle {C()} with {Ask.ask(resume[Owner])=>resume(5); Ask.tell(n,resume[Owner])=>resume()});','a read|a closed|6'),
    ('interface','interface I { Go():int \\ One+IO; } class A : I { public Go():int \\ One+IO { '+F+'def n=perform One.one(); file.Read(n) } } def i:I=A(); W(handle {i.Go()} with {One.one(resume)=>resume(1)+resume(2)});','!plain `resume'),
    ('interface-owned','interface I { Go():int \\ One+IO; } class A : I { public Go():int \\ One+IO { '+F+'def n=perform One.one(); file.Read(n) } } def i:I=A(); W(handle {i.Go()} with {One.one(resume[Owner])=>resume(1)});','a read|a closed|1'),
    ('interface-borrow','interface I { Go(x[Reader]:array[int]):int \\ One+State; } class A : I { public Go(x[Reader]:array[int]):int \\ One+State { def n=perform One.one(); x[0]+n } } def i:I=A(); W(handle {i.Go(array[40])} with {One.one(resume[Owner])=>resume(2)});','42'),
    ('override-owned','abstract class B { public abstract Go():int \\ One+IO; } class A : B { public override Go():int \\ One+IO { '+F+'def n=perform One.one(); file.Read(n) } } def i:B=A(); W(handle {i.Go()} with {One.one(resume[Owner])=>resume(1)});','a read|a closed|1'),
    ('override','abstract class B { public abstract Go():int; } class A : B { public override Go():int { '+F+'def n=perform One.one(); file.Read(n) } } def i:B=A(); W(handle {i.Go()} with {One.one(resume)=>resume(1)+resume(2)});','!cannot know'),
    # (a function value bound once to a lambda: its calls are followed to the handlers around them)
    ('bound-lambda-plain','G():int { handle { '+F+'def f=()=>perform One.one(); def n=f(); file.Read(n) } with {One.one(resume)=>resume(1)+resume(2)} } W(G());','!plain `resume'),
    ('bound-lambda-owned','G():int { handle { '+F+'def f=()=>perform One.one(); def n=f(); file.Read(n) } with {One.one(resume[Owner])=>resume(1)} } W(G());','a read|a closed|1'),
    ('value-lambda','Run(f:void->int):int { handle { f() } with { One.one(resume)=>resume(1)+resume(2) } } W(Run(()=>{ '+F+'def n=perform One.one(); file.Read(n) }));','!function value'),
    ('value-method','Run(f:void->int):int { handle { f() } with { One.one(resume)=>resume(1)+resume(2) } } W(Run(Work));','!cannot know'),
    ('value-local','Run(f:void->int):int { handle { f() } with { One.one(resume)=>resume(1)+resume(2) } } C():int { def g():int { '+F+'def n=perform One.one(); file.Read(n) } Run(g) } W(C());','!function value'),
    ('value-wraps-work','Run(f:void->int):int { handle { f() } with { One.one(resume)=>resume(1)+resume(2) } } W(Run(()=>Work()));','!function value'),
    ('held-unknown-call','Call(f:void->int):int { '+F+'def n=f(); file.Read(n) } W(handle { Call(()=>perform One.one()) } with { One.one(resume[Owner])=>resume(1) });','!function value runs'),
    ('local-function','C():int { def g():int { '+F+'def n=perform One.one(); file.Read(n) } g()+g() } W(handle {C()} with {One.one(resume[Owner])=>resume(2)});','a read|a closed|a read|a closed|4'),
    ('local-function-plain','C():int { def g():int { '+F+'def n=perform One.one(); file.Read(n) } g()+g() } W(handle {C()} with {One.one(resume)=>resume(2)});','!plain `resume'),
    ('borrow-parameter-once','Read(x[Reader]:array[int]):int { def n=perform One.one(); x[0]+n } W(handle {Read(array[40])} with {One.one(resume[Owner])=>resume(2)});','42'),
    # (running the rest again only reads the borrowed array again, and nothing changes it: a plain `resume' is fine)
    ('borrow-parameter-plain','Read(x[Reader]:array[int]):int { def n=perform One.one(); x[0]+n } W(handle {Read(array[40])} with {One.one(resume)=>resume(1)+resume(2)});','83'),
    ('wrong-policy','W(handle {Work()} with {One.one(resume[Reader])=>resume(1)});','!owned or plain'),
    ('not-a-rule','W(handle {Work()} with {One.one(resume[int])=>resume(1)});','!ownership rule'),
    ('arguments','C():int { '+F+'perform Ask.tell(7); def n=perform Ask.ask(); file.Read(n) } W(handle {C()} with {Ask.ask(resume[Owner])=>resume(4); Ask.tell(n,resume[Owner])=>{W(n); resume()}});','7|a read|a closed|4'),
    ('half-owned','C():int { '+F+'def n=perform Ask.ask(); file.Read(n) } W(handle {C()} with {Ask.ask(resume[Owner])=>resume(4); Ask.tell(n,resume)=>resume()});','!plain `resume'),
    ('loop-performs','C():int { '+F+'mutable s=0; foreach(i in [1,2,3]) s+=perform One.one(); file.Read(s) } W(handle {C()} with {One.one(resume[Owner])=>resume(5)});','a read|a closed|15'),
    ('two-files','C():int { '+F+'let g[Owner]:File=File("b"); def n=perform One.one(); file.Read(n)+g.Read(n) } W(handle {C()} with {One.one(resume[Owner])=>resume(5)});','a read|b read|b closed|a closed|10'),
    ('writer','rule Writer { exclusive; } C():int { let x[Owner]:array[int]=array[1]; def r={ let w[Writer]:array[int]=x; def n=perform One.one(); w[0]=n; n }; x[0]+r } W(handle {C()} with {One.one(resume[Owner])=>resume(5)});','10'),
    # (an async function leaves the effect to whoever awaits it, whose handler it reaches directly)
    ('async','async F():System.Threading.Tasks.Task[int] { def a=perform One.one(); a } W(1);','1'),
    # (an iterator leaves the effect to whoever steps it, whose handler it reaches directly)
    ('async-stream','F():System.Collections.Generic.IEnumerable[int] { yield perform One.one() } W(1);','1'),
    ('async-handled','async F():System.Threading.Tasks.Task[int] { handle { '+F+'def n=perform One.one(); file.Read(n) } with { One.one(resume[Owner])=>resume(3) } } W(F().Result);','a read|a closed|3'),
    ('async-await-held','async F():System.Threading.Tasks.Task[int] { handle { '+F+'await System.Threading.Tasks.Task.Delay(1); def n=perform One.one(); await System.Threading.Tasks.Task.Delay(1); file.Read(n) } with { One.one(resume[Owner])=>resume(3) } } W(F().Result);','a read|a closed|3'),
    ('async-await-never','async F():System.Threading.Tasks.Task[int] { handle { '+F+'await System.Threading.Tasks.Task.Delay(1); def n=perform One.one(); file.Read(n) } with { One.one(resume[Owner])=>0 } } W(F().Result);','a closed|0'),
    ('uncaught','Run():void { try { W(Work()) } catch { | _ => W("unhandled") } } Run();','a closed|unhandled'),
]


def ncc(path, out, *extra):
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(path), '-out:' + str(out), '-launcher-',
                        '-target-references:' + str(tc / 'references'), '-no-color', *extra],
                       capture_output=True, text=True, timeout=180)
    return r.returncode, r.stdout + r.stderr


def check(name, want, code, text, run):
    assert 'internal compiler error' not in text.lower(), (name, text)
    if want.startswith('!'):
        assert code != 0 and want[1:] in text, (name, want, text)
    else:
        assert code == 0, (name, text)
        r = subprocess.run(run, capture_output=True, text=True, timeout=60)
        got = r.stdout.strip().replace('\n', '|')
        assert got == want, (name, want, got, r.stderr)


def program(out):
    out.with_suffix('.runtimeconfig.json').write_text((tc / 'ncc.runtimeconfig.json').read_text())
    return ['dotnet', str(out)]


for name, source, want in CASES:
    if a.case and name not in a.case: continue
    main, out = work / 'main.n', work / 'main.dll'
    main.write_text(PRE + source + '\n')
    code, text = ncc(main, out)
    check(name, want, code, text, program(out))
    print('PASS:', name, flush=True)
    script = work / 'main.ns'
    script.write_text(main.read_text())
    # (a script's top level cannot leave an effect unhandled)
    if name != 'uncaught' and (tc / 'nscript.exe').exists():
        r = subprocess.run(['dotnet', str(tc / 'nscript.exe'), 'run', str(script), '--no-cache'], capture_output=True, text=True, timeout=180)
        if want.startswith('!'): assert r.returncode != 0 and want[1:] in r.stdout + r.stderr, (name, 'script', r.stdout + r.stderr)
        else: assert r.stdout.strip().replace('\n', '|') == want, (name, 'script', r.stdout, r.stderr)
        print('PASS:', name, 'as script', flush=True)

# The fact crosses a library boundary: the consumer does not see the library's source.
if not a.case or 'library' in a.case:
    library, dll = work / 'held.n', work / 'held.dll'
    library.write_text(PRE.replace('class File', 'public class File').replace('effect ', 'public effect ')
                       .replace('\nInner', '\npublic Inner').replace('\nWork', '\npublic Work').replace('rule ', 'public rule ')
                       + r'''
public interface IWork { Go():int \ One+IO; }
public interface IFree { Go():int \ One+IO; }
public class WorkImpl : IWork {
    public Go():int \ One+IO { let f[Owner]:File=File("a"); def n=perform One.one(); f.Read(n) }
}
public MakeWork():IWork { WorkImpl() }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.dll'
    for name, source, want in [
        ('library-owned', 'System.Console.WriteLine(handle {Work()} with {One.one(resume[Owner])=>resume(42)});', 'a read|a closed|42'),
        ('library-never', 'System.Console.WriteLine(handle {Work()} with {One.one(resume[Owner])=>0});', 'a closed|0'),
        ('library-plain', 'System.Console.WriteLine(handle {Work()} with {One.one(resume)=>resume(42)});', '!plain `resume'),
        ('library-free', 'System.Console.WriteLine(handle {Inner()} with {One.one(resume)=>resume(1)+resume(2)});', '3'),
        ('library-interface-owned', 'def i=MakeWork(); System.Console.WriteLine(handle {i.Go()} with {One.one(resume[Owner])=>resume(42)});', 'a read|a closed|42'),
        ('library-interface-plain', 'def i=MakeWork(); System.Console.WriteLine(handle {i.Go()} with {One.one(resume)=>resume(42)});', '!plain `resume'),
        ('library-interface-new-implementation', r'class A : IWork { public Go():int \ One+IO { let f[Owner]:File=File("a"); def n=perform One.one(); f.Read(n) } } def i:IWork=A(); System.Console.WriteLine(handle {i.Go()} with {One.one(resume[Owner])=>resume(42)});', 'a read|a closed|42'),
        ('library-interface-strengthened', r'class A : IFree { public Go():int \ One+IO { let f[Owner]:File=File("a"); def n=perform One.one(); f.Read(n) } } System.Console.WriteLine(1);', '!must require one-shot resumption'),
    ]:
        main = work / 'use.n'
        main.write_text('using held;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, program(out))
        print('PASS:', name, flush=True)
