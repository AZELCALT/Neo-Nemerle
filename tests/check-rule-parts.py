#!/usr/bin/env python3
"""Ownership rules in parts: `rule Writer { live call; use read, write, lend; exclusive; }'. How long it lives (call,
always, a borrow `x', `x within y'), what it may be used for (read, write, lend, move), whether others may hold it too,
and how often it is used up (many, once, must). The one-word rules are those combinations and keep their meaning."""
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
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-rule-parts-'))
print('Ownership rule part checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = '''W(x:object):void { System.Console.WriteLine(x) }
'''
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
# (name, source, what it prints with `|' between the lines, or `!' and a part of an error)
CASES = [
    ('composite-ok','rule Reader { live call; use read, lend; shared; } rule Owner { live always; use read, write, lend, move; exclusive; } sealed class LR { public let F[Reader]:File; public this(f[Reader]:File) -> [f] { this.F=f; } } class File { public mutable N:int; public Close():void { N=0 } } Run():void { let f[Owner]:File=File(); f.N=42; let r[Reader]:LR=LR(f); W(r.F.N); f.N=3; } Run();','42'),
    ('composite-conflict','rule Reader { live call; use read, lend; shared; } rule Owner { live always; use read, write, lend, move; exclusive; } sealed class LR { public let F[Reader]:File; public this(f[Reader]:File) -> [f] { this.F=f; } } class File { public mutable N:int; public Close():void { N=0 } } Run():void { let f[Owner]:File=File(); let r[Reader]:LR=LR(f); f.Close(); W(r.F.N); } Run();','!a shared borrow is still active'),
    ('composite-reader-read-only','rule Reader { live call; use read, lend; shared; } rule Owner { live always; use read, write, lend, move; exclusive; } Poke(a[Reader]:array[int]):void { a[0]=1; } W(1);','!read-only'),
    ('composite-same-as-word','rule A { shared; } rule B { live call; use read, lend; shared; } Get(a[A]:array[int]):int { a[0] } Get2(a[B]:array[int]):int { a[0] } rule O { owned; } Run():void { let x[O]:array[int]=array[21]; W(Get(x)+Get2(x)); } Run();','42'),
    ('missing-live','rule A { use read; shared; } W(1);','!a rule says how long it lives'),
    ('missing-use','rule A { live call; shared; } W(1);','!a rule says what it may be used for'),
    ('missing-sharing','rule A { live call; use read; } W(1);','!shared;\' or `exclusive;\''),
    ('bad-use-word','rule A { live call; use read, borrow; shared; } W(1);','!not `borrow\''),
    ('shared-writes','rule A { live call; use read, write; shared; } W(1);','!writing needs `exclusive\''),
    ('must-without-move','rule A { live always; use read; exclusive; must; } W(1);','!`must\' needs `move\''),
    ('move-for-a-call','rule A { live call; use move; exclusive; } W(1);','!lives `always\''),
    ('move-shared','rule A { live always; use read, move; shared; } W(1);','!a rule that moves is `exclusive\''),
    ('word-mixed','rule A { owned; once; } W(1);','!is a whole rule'),
    ('two-lives','rule A { live call; live always; use read; shared; } W(1);','!a rule says `live\' once'),
    ('within-call','rule A { live call within y; use read; shared; } W(1);','!name a borrow'),
    ('named-live','rule A { live x within y; use read, lend; shared; } W(1);','1'),
    ('once-and-must','rule A { live always; use read, move; exclusive; once; } rule B { live always; use write, move; exclusive; must; } W(1);','1'),
    ('old-words','rule A { owned; } rule B { shared; } rule C { exclusive; } rule D { immutable; } W(1);','1'),
    ('read-only-exclusive','rule Peek { live call; use read, lend; exclusive; } Poke(a[Peek]:array[int]):void { a[0]=1; } W(1);','!rule `Peek\' does not allow it to write'),
    ('read-only-exclusive-reads','rule Peek { live call; use read, lend; exclusive; } Get(a[Peek]:array[int]):int { a[0] } rule Owner { owned; } Run():void { let x[Owner]:array[int]=array[42]; W(Get(x)); } Run();','42'),
    ('write-only','rule Put { live call; use write; exclusive; } Fill(a[Put]:array[int]):void { a[0]=42; } rule Owner { owned; } Run():void { let x[Owner]:array[int]=array(1); Fill(x); W(x[0]); } Run();','42'),
    ('write-only-reads','rule Put { live call; use write; exclusive; } Fill(a[Put]:array[int]):int { a[0] } W(1);','!rule `Put\' does not allow it to read'),
    ('no-lend','rule Look { live call; use read; shared; } rule Reader { shared; } Inner(a[Reader]:array[int]):int { a[0] } Outer(a[Look]:array[int]):int { Inner(a) } W(1);','!rule `Look\' does not allow it to lend'),
    ('lend','rule Look { live call; use read, lend; shared; } rule Reader { shared; } Inner(a[Reader]:array[int]):int { a[0] } Outer(a[Look]:array[int]):int { Inner(a) } rule Owner { owned; } Run():void { let x[Owner]:array[int]=array[42]; W(Outer(x)); } Run();','42'),
    ('owner-no-write','rule Keep { live always; use read, lend, move; exclusive; } Run():void { let x[Keep]:array[int]=array[1]; x[0]=2; } W(1);','!rule `Keep\' does not allow it to write'),
    ('owner-no-write-moves','rule Keep { live always; use read, lend, move; exclusive; } Take(a[Keep]:array[int]):int { a[0] } Run():void { let x[Keep]:array[int]=array[42]; W(Take(x)); } Run();','42'),
    ('must-spent','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Commit(t[Owner]:Log):int { t.N } Run():void { let t[Tx]:Log=Log(); t.N=42; W(Commit(t)); } Run();','42'),
    ('must-left','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Run():void { let t[Tx]:Log=Log(); t.N=42; W(t.N); } Run();','!rule `Tx\' says it must be used up'),
    ('must-one-path','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Commit(t[Owner]:Log):int { t.N } Run(b:bool):void { let t[Tx]:Log=Log(); when(b) W(Commit(t)); } Run(true);','!on every path'),
    ('must-both-paths','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Commit(t[Owner]:Log):int { t.N } Drop(t[Owner]:Log):void { _=t } Run(b:bool):void { let t[Tx]:Log=Log(); t.N=42; if(b) W(Commit(t)) else Drop(t); } Run(true);','42'),
    ('must-returned','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Make():Log { let t[Tx]:Log=Log(); t.N=42; t } W(Make().N);','!an ownership-qualified destination'),
    ('must-parameter','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Keep(t[Tx]:Log):int { t.N } W(1);','!must be used up'),
    ('must-parameter-spent','rule Tx { live always; use read, write, lend, move; exclusive; must; } rule Owner { owned; } class Log { public mutable N:int; } Commit(t[Owner]:Log):int { t.N } Pass(t[Tx]:Log):int { Commit(t) } Run():void { let t[Tx]:Log=Log(); t.N=42; W(Pass(t)); } Run();','42'),
    ('once-call','rule Once { live always; use read, lend, move; exclusive; once; } Run():void { let f[Once]:int->int=fun(x:int){x+1}; W(f(41)); } Run();','42'),
    ('once-twice','rule Once { live always; use read, lend, move; exclusive; once; } Run():void { let f[Once]:int->int=fun(x:int){x+1}; W(f(1)); W(f(2)); } Run();','!moved'),
    ('once-value-moves-once','rule Once { live always; use read, lend, move; exclusive; once; } rule Owner { owned; } class Log { public mutable N:int; } Take(t[Owner]:Log):int { t.N } Run():void { let t[Once]:Log=Log(); t.N=42; W(Take(t)); W(Take(t)); } Run();','!moved'),
    ('live-label-ok','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule Lent { live x; use read, lend; shared; } Get(f[Lent]:File[x]):int { f.N } Run():void { let f[Owner]:File=File(); f.N=42; W(Get(f)); } Run();','42'),
    ('live-label-missing','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule Lent { live x; use read, lend; shared; } Get(f[Lent]:File):int { f.N } W(1);','!rule `Lent\' lives as long as borrow `x\''),
    ('live-label-other','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule Lent { live x; use read, lend; shared; } Get(f[Lent]:File[y]):int { f.N } W(1);','!lives as long as borrow `x\''),
    ('within-unnamed','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule In { live x within z; use read, lend; shared; } Get(f[In]:File[x]):int { f.N } W(1);','!does not name'),
    ('within-return','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule In { live x within y; use read, lend; shared; } Pick(a[In]:File[x], b:File[y]):File[x] { b } Run():void { let a[Owner]:File=File(); def b=File(); b.N=42; W(Pick(a,b).Read()); } Run();','42'),
    ('no-within-return','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } Pick(a:File[x], b:File[y]):File[x] { b } W(1);','!the result does not name it'),
    ('within-keeps-both','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule In { live x within y; use read, lend; shared; } Pick(a[In]:File[x], b:File[y]):File[x] { b } Run():void { let a[Owner]:File=File(); mutable b=File(); def r=Pick(a,b); b=File(); W(r.Read()); } Run();','!`b\' is borrowed by `r\''),
    ('no-within-only-x','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } Pick(a:File[x], b:File[y]):File[x] { a } Run():void { def a=File(); a.N=42; mutable b=File(); def r=Pick(a,b); b=File(); W(r.Read()); } Run();','42'),
    ('within-field','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } rule In { live x within y; use read, lend; shared; } struct R[x] { public file : File[x]; public this(a[In]:File[x], f:File[y]) { file=f; } } Run():void { def f=File(); f.N=42; let a[Owner]:File=File(); def r=R(a,f); W(r.file.Read()); } Run();','42'),
    ('no-within-field','class File { public mutable N:int; public Read():int { N } } rule Owner { owned; } struct R[x] { public file : File[x]; public this(f:File[y]) { file=f; } } W(1);','!a borrow field is set in a constructor'),
    ('fits-write','rule Peek { live always; use read, lend, move; exclusive; } rule Edit { live call; use read, write, lend; exclusive; } Set(a[Edit]:array[int]):void { a[0]=1; } Run():void { let x[Peek]:array[int]=array[0]; Set(x); } W(1);','!does not allow what parameter rule `Edit\' asks: write'),
    ('fits-ok','rule Mine { live always; use read, write, lend, move; exclusive; } rule Edit { live call; use read, write, lend; exclusive; } Set(a[Edit]:array[int]):void { a[0]=42; } Run():void { let x[Mine]:array[int]=array[0]; Set(x); W(x[0]); } Run();','42'),
    ('fits-read-from-write-only','rule Put { live always; use write, lend, move; exclusive; } rule Look { live call; use read, lend; shared; } Get(a[Look]:array[int]):int { a[0] } Run():void { let x[Put]:array[int]=array[0]; W(Get(x)); } W(1);','!asks: read'),
    ('keeper-multishot','rule Keep { live always; use read, write, lend; exclusive; } effect Ask { def ask():int; } Work():int { let a[Keep]:array[int]=array[1]; def n=perform Ask.ask(); a[0]+=n; a[0] } Answer():int { handle { Work() } with { Ask.ask(resume) => resume(1)+resume(2) } } W(Answer());','6'),
    ('owner-multishot','rule Owner { owned; } effect Ask { def ask():int; } Work():int { let a[Owner]:array[int]=array[1]; def n=perform Ask.ask(); a[0]+=n; a[0] } Answer():int { handle { Work() } with { Ask.ask(resume) => resume(1)+resume(2) } } W(Answer());','!take it as `resume[Owner]\''),
    ('keeper-no-move','rule Keep { live always; use read, write, lend; exclusive; } effect Ask { def ask():int; } rule Owner { owned; } Take(a[Owner]:array[int]):int { a[0] } Run():void { let a[Keep]:array[int]=array[1]; W(Take(a)); } W(1);','!does not allow it to move'),
    ('keeper-fresh','rule Keep { live always; use read, write, lend; exclusive; } effect Ask { def ask():int; } Run():void { let a[Keep]:array[int]=array[41]; a[0]+=1; W(a[0]); } Run();','42'),
    ('keeper-disposable-multishot','rule Keep { live always; use read, write, lend; exclusive; } effect Ask { def ask():int; } class F : System.IDisposable { public Dispose():void { } } Work():int { let f[Keep]:F=F(); def n=perform Ask.ask(); _=f; n } Answer():int { handle { Work() } with { Ask.ask(resume) => resume(1)+resume(2) } } W(Answer());','!take it as `resume[Owner]\''),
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


# A library's rules keep their parts, and its signatures their `within'.
if not a.case or 'library' in a.case:
    library, dll = work / 'rules.n', work / 'rules.dll'
    library.write_text('''public rule Peek { live always; use read, lend, move; exclusive; }
public rule Edit { live call; use read, write, lend; exclusive; }
public rule Tx { live always; use read, write, lend, move; exclusive; must; }
public rule In { live x within y; use read, lend; shared; }
public rule Owner { owned; }
public class File { public mutable N:int; public Read():int { N } }
public Set(a[Edit]:array[int]):void { a[0]=42; }
public Commit(t[Owner]:File):int { t.N }
public Pick(a[In]:File[x], b:File[y]):File[x] { b }
''')
    code, text = ncc(library, dll, '-target:library')
    assert code == 0, text
    library.unlink()
    out = work / 'use.exe'
    for name, source, want in [
        ('library-fits', 'Run():void { let x[Peek]:array[int]=array[0]; Set(x); } System.Console.WriteLine(1);', '!asks: write'),
        ('library-write', 'Run():void { let x[Peek]:array[int]=array[0]; x[0]=1; } System.Console.WriteLine(1);', '!does not allow it to write'),
        ('library-must', 'Run():void { let t[Tx]:File=File(); t.N=1; } System.Console.WriteLine(1);', '!must be used up'),
        ('library-must-spent', 'Run():void { let t[Tx]:File=File(); t.N=42; System.Console.WriteLine(Commit(t)); } Run();', '42'),
        ('library-within', 'Run():void { let a[Owner]:File=File(); mutable b=File(); b.N=42; def r=Pick(a,b); System.Console.WriteLine(r.N); b=File(); } Run();', '42'),
        ('library-within-keeps-both', 'Run():void { let a[Owner]:File=File(); mutable b=File(); def r=Pick(a,b); b=File(); System.Console.WriteLine(r.N); } Run();', '!`b\' is borrowed by `r\''),
    ]:
        main = work / 'use.n'
        main.write_text('using rules;\n' + source + '\n')
        code, text = ncc(main, out, '-r:' + str(dll))
        check(name, want, code, text, out)
        print('PASS:', name, flush=True)
