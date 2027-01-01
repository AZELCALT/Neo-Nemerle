#!/usr/bin/env python3
"""Logic races: the automatic lock is let go at every ordinary call, so a check or read before a call and a write after
it relies on no other thread writing that storage at the call. Each method's summary (in its DLL too) says what it writes
and relies on through its parameters; where code runs on several threads, each rely is held against everything that runs
at the same time. A writer there is a logic race: an error by default, `-logic-races:warning' or `off' lowers it."""
import argparse
import concurrent.futures
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-logic-races-'))
print('Logic race checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = ('using Nemerle.Imperative;\nclass Account { public mutable Balance : int; }\n'
       'Log(text : string) : void { System.Console.Error.WriteLine(text) }\nNext(n : int) : int { n + 1 }\n')
TWO = 'def a = System.Threading.Thread({0}); def b = System.Threading.Thread({1}); a.Start(); b.Start(); a.Join(); b.Join();'
WITHDRAW = 'def Withdraw() : void { when (acct.Balance >= 10) { Log("w"); acct.Balance = acct.Balance - 10 } }'
PAYER = 'def Payer() : void { acct.Balance = 50 }'
TAKE = 'public module Bank { public Take(a : Account) : void { when (a.Balance >= 5) { Log("take"); a.Balance = a.Balance - 5 } } }'

def body(code):
    return PRE + 'Run() : void { def acct = Account(); acct.Balance = 100; ' + code + ' }\nRun();\n'

OBJECT = (PRE + 'class Bank { public mutable Money : int = 50; public Take(n : int) : void { when (Money >= n) { Note(); Money = Money - n } } Note() : void { Log("n") } }\n'
          'Run() : void { def b = Bank(); def taker() : void { b.Take(5) } def putter() : void { b.Money = 7 } putter(); taker(); USE }\nRun();\n')
TWICE = ('using Nemerle.Assertions;\n' + PRE + 'class Counter { mutable count : int; fact { 0 <= count && count <= 1000 }\n'
         'public Step() : void requires count < 1000 ensures count == old(count) + 1 { count = count + 1 }\n'
         'public Twice() : int requires count < 900 { def before = count; Step(); Step(); fact { count == before + 2 } count } }\n'
         'Run() : void { def c = Counter(); def w() : void { _ = c.Twice() } USE }\nRun();\n')
LEFT = (PRE + 'class Job { public mutable Money : int = 50; mutable t : System.Threading.Thread;\n'
        'public Take(n : int) : void { when (Money >= n) { Log("t"); Money = Money - n } }\n'
        'public Start() : void { t = System.Threading.Thread(() => Money = 7); t.Start() }\npublic Stop() : void { t.Join() }\n'
        'public StartTaker() : void { t = System.Threading.Thread(() => Take(2)); t.Start() }\n'
        'public Whole() : void { def w = System.Threading.Thread(() => Money = 7); w.Start(); w.Join() } }\n'
        'Begin(j : Job) : void { j.Start() }\nRun() : void { def j = Job(); USE }\nRun();\n')
FACT = (PRE + 'class Span { mutable lo : int; mutable hi : int; fact { lo <= hi }\n'
        'public Lift(n : int) : void { when (n >= lo && n < 1000) hi = n }\npublic Lower(n : int) : void { when (n <= hi) { System.Console.Write(""); lo = n } } }\n'
        'Run() : void { def s = Span(); def up() : void { s.Lift(5) } def down() : void { s.Lower(3) } USE }\nRun();\n')

# (name, source, extra options, `!' and a part of the error, `~' and a part of a warning, or '' for a clean compile)
CASES = [
    ('check-then-write', body(WITHDRAW + PAYER + TWO.format('Withdraw', 'Payer')), [],
     "!logic race: `acct.Balance' is checked at line"),
    ('writer-named', body(WITHDRAW + PAYER + TWO.format('Withdraw', 'Payer')), [], "!`Payer' writes `acct.Balance'"),
    ('read-call-write', body('def Bump() : void { acct.Balance = Next(acct.Balance) }' + PAYER + TWO.format('Bump', 'Payer')), [],
     '!an update made there is lost'),
    ('copy-call-write', body('def Copy() : void { def v = acct.Balance; Log("c"); acct.Balance = v + 1 }' + PAYER + TWO.format('Copy', 'Payer')), [],
     '!uses its value read at line'),
    ('started-in-a-loop', body(WITHDRAW + 'def ts = System.Collections.Generic.List(); foreach (_ in [1, 2, 3]) ts.Add(System.Threading.Thread(Withdraw)); foreach (t in ts) t.Start();'), [],
     '!another run of'),
    ('started-twice', body(WITHDRAW + TWO.format('Withdraw', 'Withdraw')), [], '!another run of'),
    ('parallel-body', body('_ = System.Threading.Tasks.Parallel.For(0, 4, _ => { when (acct.Balance >= 10) { Log("p"); acct.Balance = acct.Balance - 10 } });'), [],
     '!another run of'),
    ('through-a-call', PRE + TAKE + '\nRun() : void { def acct = Account(); def Taker() : void { Bank.Take(acct) } ' + PAYER + TWO.format('Taker', 'Payer') + ' }\nRun();\n', [],
     "!`Take' relies on `acct.Balance'"),
    # (nothing else writes it while it runs; writes before the first start do not count)
    ('only-writer', body(WITHDRAW + 'def t = System.Threading.Thread(Withdraw); t.Start(); t.Join();'), [], ''),
    ('explicit-lock', body('def Locked() : void { lock (acct) { when (acct.Balance >= 10) { Log("l"); acct.Balance = acct.Balance - 10 } } }'
                           + PAYER + TWO.format('Locked', 'Payer')), [], ''),
    ('no-call-between', body('def Fine() : void { when (acct.Balance >= 10) acct.Balance = acct.Balance - 10 }' + PAYER + TWO.format('Fine', 'Payer')), [], ''),
    ('one-thread', PRE + 'Run() : void { def acct = Account(); when (acct.Balance >= 10) { Log("s"); acct.Balance = acct.Balance - 10 } }\nRun();\n', [], ''),
    ('as-warning', body(WITHDRAW + PAYER + TWO.format('Withdraw', 'Payer')), ['-logic-races:warning'], '~logic race:'),
    # (methods of an object, with what they rely on about its fields)
    ('object-method', OBJECT.replace('USE', TWO.format('taker', 'putter')), [], "!`Take' relies on `b.Money'"),
    ('object-method-one-thread', OBJECT.replace('USE', 'taker(); putter();'), [], ''),
    ('started-from-map', OBJECT.replace('USE', 'def ts = [1, 2].Map(_ => System.Threading.Thread(taker)); ts.Iter(t => t.Start()); putter();'), [], '!relies on'),
    ('started-once', OBJECT.replace('USE', 'def t = System.Threading.Thread(() => b.Take(3)); t.Start(); t.Join(); putter();'), [], ''),
    ('after-join', OBJECT.replace('USE', 'def ts = [1, 2].Map(_ => System.Threading.Thread(putter)); ts.Iter(t => t.Start()); ts.Iter(t => t.Join()); '
                                         'when (b.Money > 3) { Log("j"); b.Money = b.Money - 1 }'), [], ''),
    ('static-field', PRE + 'mutable total : int = 0;\nAdd(n : int) : void { when (total + n < 100) { Log("s"); total = total + n } }\n'
                     'Run() : void { ' + TWO.format('() => Add(3)', '() => Add(4)') + ' }\nRun();\n', [], "!`Add' relies on `total'"),
    ('by-method-name', PRE + 'mutable total : int = 0;\nAdd() : void { when (total < 100) { Log("s"); total = total + 1 } }\nClear() : void { total = 0 }\n'
                       'Run() : void { ' + TWO.format('Add', 'Clear') + ' }\nRun();\n', [], "!`Add' relies on `total'"),
    ('kept-over-length', PRE + 'mutable total : int = 0;\nmutable name : string = "ab";\nAdd() : void { when (total < 100) { def n = name.Length; total = total + n } }\n'
                         'Run() : void { ' + TWO.format('Add', 'Add') + ' }\nRun();\n', [], ''),
    ('own-property', PRE + 'class P { public N : int { get; set; } public Up() : void { when (N < 9) N = N + 1 } }\n'
                     'Run() : void { def p = P(); def u() : void { p.Up() } ' + TWO.format('u', 'u') + ' }\nRun();\n', [], ''),
    ('property-from-outside', PRE + 'class P { public N : int { get; set; } }\n'
                              'Run() : void { def p = P(); def u() : void { when (p.N < 9) p.N = p.N + 1 } ' + TWO.format('u', 'u') + ' }\nRun();\n', [], "!`p.N'"),
    ('fact-after-two-calls', PRE + 'class C { mutable v : int; public Put(n : int) : void { v = n } public Work() : void { System.Console.Write(""); v = 5; System.Console.Write(""); fact { v == 5 } } }\n'
                             'Run() : void { def c = C(); def w() : void { c.Work() } def p() : void { c.Put(1) } ' + TWO.format('w', 'p') + ' }\nRun();\n', [],
     "!the proof of the fact `v == 5' needs `v'"),
    ('promise-between-calls', TWICE.replace('USE', TWO.format('w', 'w')), [], "!the proof of the fact `count == before + 2' needs `count'"),
    ('promise-one-thread', TWICE.replace('USE', 'w(); w();'), [], ''),
    # (objects in a chain: the paths must not grow for ever)
    ('chain', PRE + 'class Node { public mutable a : Node; public mutable b : Node; public mutable n : int;\n'
              'public Up() : void { when (n > 0) { Log("u"); n = n - 1 } when (a != null) a.Down(); when (b != null) b.Up() }\n'
              'public Down() : void { when (n < 9) { Log("d"); n = n + 1 } when (a != null) a.Up(); when (b != null) b.Down(); Turn(a, b) }\n'
              'public Turn(x : Node, y : Node) : void { when (x != null) x.Turn(y.a, x.b); when (y != null) y.Turn(x, y.b); a = y } }\n'
              'Run() : void { def n = Node(); n.Up(); n.Down() }\nRun();\n', [], ''),
    # (threads that a method leaves running when it ends)
    ('left-running', LEFT.replace('USE', 'j.Start(); j.Take(5)'), [], "!that `Start' leaves running writes `j.Money'"),
    ('left-running-relies', LEFT.replace('USE', 'j.StartTaker(); j.Money = 3'), [], "!`Run' writes `j.Money'"),
    ('left-running-both', LEFT.replace('USE', 'j.Start(); j.StartTaker()'), [], "!leaves running writes `j.Money'"),
    ('left-running-deeper', LEFT.replace('USE', 'Begin(j); j.Take(5)'), [], "!leaves running writes `j.Money'"),
    ('left-running-before', LEFT.replace('USE', 'j.Take(5); j.Start()'), [], ''),
    ('left-running-waited', LEFT.replace('USE', 'j.Start(); j.Stop(); j.Take(5)'), [], ''),
    ('left-running-other-object', LEFT.replace('USE', 'def k = Job(); j.Start(); k.Take(5)'), [], ''),
    ('waited-inside', LEFT.replace('USE', 'j.Whole(); j.Take(5)'), [], ''),
    # (facts: what a proof keeps about a field over a call that only another thread can change it in)
    ('fact-over-a-library-call', FACT.replace('USE', TWO.format('up', 'down')), [], "!the proof of the fact `lo <= hi' needs `hi'"),
    ('fact-one-thread', FACT.replace('USE', 'up(); down();'), [], ''),
    ('fact-in-a-lock', FACT.replace('{ when (n <= hi) { System.Console.Write(""); lo = n } }', '{ lock (this) { when (n <= hi) { System.Console.Write(""); lo = n } } }')
                       .replace('USE', TWO.format('up', 'down')), [], ''),
    ('standing-fact', PRE + 'class C { mutable v : int; public Put(n : int) : void { v = n } public Work() : void { v = 5; fact { v == 5 } System.Console.Write(""); } }\n'
                      'Run() : void { def c = C(); def w() : void { c.Work() } def p() : void { c.Put(1) } ' + TWO.format('w', 'p') + ' }\nRun();\n', [],
     "!the proof of the fact `v == 5' needs `v'"),
    ('off', body(WITHDRAW + PAYER + TWO.format('Withdraw', 'Payer')), ['-logic-races:off'], ''),
    # (which method a call reaches: one that overrides it, a class behind an interface, one of several with its name)
    ('reaches-value-first', 'using System.Threading;\nclass C { public mutable N:int; }\nmodule G { public Up(a:int,c:C):void { when(c.N<a) { System.Threading.Thread.Sleep(1); c.N=c.N+1 } } }\ndef c=C();\ndef t=Thread(fun() { G.Up(10,c) }); def u=Thread(fun() { G.Up(10,c) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-value-between', 'using System.Threading;\nclass C { public mutable N:int; }\nmodule G { public Up(d:C,a:int,c:C):void { when(c.N<a) { System.Threading.Thread.Sleep(1); c.N=c.N+d.N } } }\ndef c=C();\ndef t=Thread(fun() { G.Up(c,10,C()) }); def u=Thread(fun() { G.Up(c,10,C()) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     ''),
    ('reaches-base-call', 'using System.Threading;\nclass B { public mutable N:int; public virtual Step():void { } }\nclass C : B { public override Step():void { when(N<10) { System.Threading.Thread.Sleep(1); N=N+1 } } public Go():void { base.Step() } }\n\ndef c=C();\ndef t=Thread(fun() { c.Go() }); def u=Thread(fun() { c.Go() });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     ''),
    ('reaches-library-interface', 'using System.Threading;\nclass C : System.IDisposable { public mutable N:int; public Dispose():void { when(N<10) { System.Threading.Thread.Sleep(1); N=N+1 } } }\nmodule G { public Run(b:System.IDisposable):void { b.Dispose() } }\ndef c=C();\ndef t=Thread(fun() { G.Run(c) }); def u=Thread(fun() { G.Run(c) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-override-races', 'using System.Threading;\nclass B { public mutable N:int; public virtual Step():void { } }\nclass C : B { public override Step():void { when(N<10) { System.Threading.Thread.Sleep(1); N=N+1 } } }\nmodule G { public Run(b:B):void { b.Step() } }\ndef c=C();\ndef t=Thread(fun() { G.Run(c) }); def u=Thread(fun() { G.Run(c) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-interface-races', 'using System.Threading;\ninterface I { Step():void; }\nclass C : I { public mutable N:int; public Step():void { when(N<10) { System.Threading.Thread.Sleep(1); N=N+1 } } }\nmodule G { public Run(b:I):void { b.Step() } }\ndef c=C();\ndef t=Thread(fun() { G.Run(c) }); def u=Thread(fun() { G.Run(c) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-override-writes', 'using System.Threading;\nclass C { public mutable N:int; public virtual Zero():void { } public Step():void { when(N<10) { System.Threading.Thread.Sleep(1); } } }\nclass D : C { public override Zero():void { N=0 } }\n\ndef c=D();\ndef t=Thread(fun() { c.Step(); c.Zero() }); def u=Thread(fun() { c.Step(); c.Zero() });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     ''),
    ('reaches-overload-first', 'using System.Threading;\nclass C { public mutable N:int; public Step(a:int):void { when(N<a) { System.Threading.Thread.Sleep(1); N=N+1 } } public Step(s:string):void { System.Console.Write(s) } }\n\ndef c=C();\ndef t=Thread(fun() { c.Step(3) }); def u=Thread(fun() { c.Step(3) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-overload-last', 'using System.Threading;\nclass C { public mutable N:int; public Step(s:string):void { System.Console.Write(s) } public Step(a:int):void { when(N<a) { System.Threading.Thread.Sleep(1); N=N+1 } } }\n\ndef c=C();\ndef t=Thread(fun() { c.Step(3) }); def u=Thread(fun() { c.Step(3) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
    ('reaches-overload-other', 'using System.Threading;\nclass C { public mutable N:int; public Step(s:string):void { System.Console.Write(s) } public Step(a:int):void { when(N<a) { System.Threading.Thread.Sleep(1); N=N+1 } } }\n\ndef c=C();\ndef t=Thread(fun() { c.Step("") }); def u=Thread(fun() { c.Step("") });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     ''),
    ('reaches-overload-helper', 'using System.Threading;\nclass C { public mutable N:int; }\nmodule G { public Up(c:C):void { Up(c,10) } public Up(c:C,a:int):void { when(c.N<a) { System.Threading.Thread.Sleep(1); c.N=c.N+1 } } }\ndef c=C();\ndef t=Thread(fun() { G.Up(c) }); def u=Thread(fun() { G.Up(c) });\nt.Start(); u.Start(); t.Join(); u.Join(); System.Console.WriteLine(1);\n', [],
     '!logic race'),
]

failed = []
def compile(name, source, options):
    main = work / (name.replace('-', '_') + '.n')
    main.write_text(source)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(main.with_suffix('.exe')),
                        '-target-references:' + str(tc / 'references'), '-no-color'] + options,
                       capture_output=True, text=True, timeout=300, cwd=work)
    return r.returncode, r.stdout + r.stderr

with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results = list(pool.map(lambda case: compile(*case[:3]), CASES))
for (name, source, options, want), (code, text) in zip(CASES, results):
    if want.startswith('!'):
        ok = code != 0 and want[1:] in text
    elif want.startswith('~'):
        ok = code == 0 and want[1:] in text
    else:
        ok = code == 0 and 'logic race' not in text
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print(text[-1500:])

# One object under two names: `def k = c', what a method returns, a choice, a static field. A race through the second
# name is the same race; two objects, a new object, another field or one thread are not. Same answers with -parallel.
BOX = '''using System.Threading;
class Counter { public mutable N : int; public mutable M : int; }
class Box { public mutable c : Counter = Counter(); public mutable d : Counter = Counter(); public static mutable S : Counter = Counter();
  public Get() : Counter { c } public Pick(b : bool) : Counter { if (b) c else d } public Fresh() : Counter { Counter() } public Log() : void { System.Console.Write("") }
  public static Do(b : Box, k : Counter) : void { when (k.N < 10) { b.Log(); k.N = k.N + 1 } }
    '''
def boxed(methods, first='Bump()', second=None):
    return BOX + methods + ' }\nmodule M { public Main() : void { def b = Box(); def t = Thread(() => b.' + first + '); def u = Thread(() => b.' + (second or first) + '); t.Start(); u.Start(); t.Join(); u.Join(); } }\n'
USED = 'when (k.N < 10) { Log(); k.N = k.N + 1 }'
SECOND_NAME = {
    'direct': boxed('public Bump() : void { when (c.N < 10) { Log(); c.N = c.N + 1 } }'),
    'callee': boxed('public Bump() : void { Do(this, c) }'),
    'local': boxed('public Bump() : void { def k = c; ' + USED + ' }'),
    'mixed': boxed('public Bump() : void { def k = c; when (c.N < 10) { Log(); k.N = 5 } }'),
    'mixed-back': boxed('public Bump() : void { def k = c; when (k.N < 10) { Log(); c.N = 5 } }'),
    'getter': boxed('public Bump() : void { def k = Get(); ' + USED + ' }'),
    'callee-get': boxed('public Bump() : void { Do(this, Get()) }'),
    'pick': boxed('public Bump() : void { def k = Pick(true); ' + USED + ' }'),
    'choice': boxed('public Bump() : void { def k = if (d.N == 0) c else d; ' + USED + ' }'),
    'two-names': boxed('public Bump() : void { def j = c; def k = j; ' + USED + ' }'),
    'mutable-name': boxed('public Bump() : void { mutable k = d; k = c; ' + USED + ' }'),
    'static': boxed('public Bump() : void { def k = S; ' + USED + ' }'),
    'other-writes-by-name': boxed('public Bump() : void { when (c.N < 10) { Log(); c.N = c.N + 1 } } public Put() : void { def k = Get(); k.N = 3 }', 'Bump()', 'Put()'),
    'stored-before': boxed('public Bump() : void { d = c; def k = d; ' + USED + ' }'),
}
SECOND_NAME_QUIET = {
    'fresh': boxed('public Bump() : void { def k = Counter(); ' + USED + ' }'),
    'fresh-call': boxed('public Bump() : void { def k = Fresh(); ' + USED + ' }'),
    'other-field': boxed('public Bump() : void { def k = c; ' + USED + ' } public Put() : void { def k = c; k.M = 3 }', 'Bump()', 'Put()'),
    'other-object': boxed('public Bump() : void { def k = c; ' + USED + ' } public Put() : void { def k = d; k.N = 3 }', 'Bump()', 'Put()'),
    'only-reads': boxed('public Bump() : void { def k = c; ' + USED + ' } public Look() : void { def k = c; _ = k.N }', 'Bump()', 'Look()'),
    'locked': boxed('public Bump() : void { lock (this) { def k = c; ' + USED + ' } }'),
    'no-call-between': boxed('public Bump() : void { def k = c; when (k.N < 10) k.N = k.N + 1 }'),
    'one-thread': BOX + 'public Bump() : void { def k = c; ' + USED + ' } }\nmodule M { public Main() : void { def b = Box(); b.Bump(); b.Bump(); } }\n',
    'two-boxes': BOX + 'public Bump() : void { def k = c; ' + USED + ' } }\nmodule M { public Main() : void { def a = Box(); def b = Box(); def t = Thread(() => a.Bump()); def u = Thread(() => b.Bump()); t.Start(); u.Start(); t.Join(); u.Join(); } }\n',
}
def second_name(case):
    name, source, options = case
    return compile('second-name-' + name + ('-parallel' if options else ''), source, options)
named = [(name, source, options) for cases in (SECOND_NAME, SECOND_NAME_QUIET) for name, source in cases.items() for options in ([], ['-parallel'])]
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    for (name, source, options), (code, text) in zip(named, pool.map(second_name, named)):
        ok = code != 0 and 'logic race' in text if name in SECOND_NAME else code == 0 and 'logic race' not in text
        label = 'second-name-' + name + ('-parallel' if options else '')
        print(('PASS: ' if ok else 'FAIL: ') + label, flush=True)
        if not ok:
            failed.append(label); print(text[-1500:])
# (and when the class is in a DLL: its summaries name the object, not the local that held it)
(work / 'boxes.n').write_text(BOX.replace('class ', 'public class ') + ' public Bump() : void { def k = Get(); ' + USED + ' }\n public Calm() : void { def k = Counter(); ' + USED + ' } }\n')
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(work / 'boxes.n'), '-target:library', '-out:' + str(work / 'boxes.dll'),
                    '-target-references:' + str(tc / 'references'), '-no-color'], capture_output=True, text=True, timeout=300, cwd=work)
for name, call, want in [('second-name-from-a-dll', 'Bump', True), ('second-name-from-a-dll-quiet', 'Calm', False)]:
    code, text = compile(name, 'using boxes;\nRun() : void { def b = Box(); def go() : void { b.' + call + '() } ' + TWO.format('go', 'go') + ' }\nRun();\n', ['-r:' + str(work / 'boxes.dll')])
    ok = r.returncode == 0 and (code != 0 and 'logic race' in text if want else code == 0)
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print((r.stdout + r.stderr)[-800:]); print(text[-1500:])

# (a library's summary travels in its DLL: a caller in another compile is checked with it)
lib = work / 'bank.n'
lib.write_text(PRE.replace('Log(', 'public Log(') .replace('class Account', 'public class Account') + TAKE + '\n')
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(lib), '-target:library', '-out:' + str(work / 'bank.dll'),
                    '-target-references:' + str(tc / 'references'), '-no-color'], capture_output=True, text=True, timeout=300, cwd=work)
user = work / 'user.n'
user.write_text('using bank;\nRun() : void { def acct = Account(); def Taker() : void { Bank.Take(acct) } def Payer() : void { acct.Balance = 50 } '
                + TWO.format('Taker', 'Payer') + ' }\nRun();\n')
u = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(user), '-r:' + str(work / 'bank.dll'), '-out:' + str(work / 'user.exe'),
                    '-target-references:' + str(tc / 'references'), '-no-color'], capture_output=True, text=True, timeout=300, cwd=work)
ok = r.returncode == 0 and u.returncode != 0 and "`Take' relies on `acct.Balance'" in u.stdout + u.stderr
print(('PASS: ' if ok else 'FAIL: ') + 'from-a-dll', flush=True)
if not ok:
    failed.append('from-a-dll'); print((r.stdout + r.stderr)[-800:]); print((u.stdout + u.stderr)[-1500:])

# (and so do the threads its methods leave running)
(work / 'jobs.n').write_text(LEFT[:LEFT.index('Begin(')].replace('Log(text', 'public Log(text').replace('class Job', 'public class Job').replace('class Account', 'public class Account'))
r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(work / 'jobs.n'), '-target:library', '-out:' + str(work / 'jobs.dll'),
                    '-target-references:' + str(tc / 'references'), '-no-color'], capture_output=True, text=True, timeout=300, cwd=work)
for name, use, want in [('left-running-from-a-dll', 'j.Start(); j.Take(5)', True), ('left-running-from-a-dll-waited', 'j.Start(); j.Stop(); j.Take(5)', False)]:
    code, text = compile(name, 'using jobs;\nRun() : void { def j = Job(); ' + use + ' }\nRun();\n', ['-r:' + str(work / 'jobs.dll')])
    ok = r.returncode == 0 and (code != 0 and "leaves running writes `j.Money'" in text if want else code == 0)
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print((r.stdout + r.stderr)[-800:]); print(text[-1500:])

# (incremental: the file that starts the threads is typed again, so a callee changed in another file is seen)
inc = work / 'inc'; inc.mkdir()
(inc / 'bank.n').write_text(PRE + 'public module Bank { public Take(a : Account) : void { a.Balance = a.Balance - 5 } }\n')
(inc / 'main.n').write_text('using bank;\nRun() : void { def acct = Account(); def Taker() : void { Bank.Take(acct) } def Payer() : void { acct.Balance = 50 } '
                            + TWO.format('Taker', 'Payer') + ' }\nRun();\n')
def build():
    return subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(inc / 'bank.n'), str(inc / 'main.n'), '-out:' + str(inc / 'main.exe'),
                           '-incremental:' + str(inc / 'cache'), '-target-references:' + str(tc / 'references'), '-no-color'],
                          capture_output=True, text=True, timeout=300, cwd=inc)
first = build()
(inc / 'bank.n').write_text(PRE + TAKE.replace('public module', 'public module') + '\n')
second = build()
ok = first.returncode == 0 and second.returncode != 0 and "`Take' relies on `acct.Balance'" in second.stdout + second.stderr
print(('PASS: ' if ok else 'FAIL: ') + 'incremental-callee-change', flush=True)
if not ok:
    failed.append('incremental-callee-change'); print((first.stdout + first.stderr)[-800:]); print((second.stdout + second.stderr)[-1500:])

# (the lock is kept over what runs no code of the program: another thread never sees a fact half way)
SEEN = """public class Pair {
  mutable lo : int; mutable hi : int; mutable name : string = "ab"; public Tag : int { get; set; }
  fact { lo <= hi }
  public Set(a : int, b : int) : void { when (a <= b && a >= 0 && b < 1000000) { lo = a; USE; hi = b } }
  public Bad() : bool { lo > hi }
}
def p = Pair(); mutable bad = 0; mutable stop = false;
def writer() { for (mutable i = 0; i < 400000; i++) if (i % 2 == 0) p.Set(900, 1000) else p.Set(1, 2); stop = true }
def reader() { while (!stop) when (p.Bad()) bad++ }
def t = System.Threading.Thread(writer); def r = System.Threading.Thread(reader); t.Start(); r.Start(); t.Join(); r.Join();
System.Console.WriteLine(bad == 0);
"""
def seen(case):
    name, use = case
    code, text = compile(name, SEEN.replace('USE', use), [])
    if code != 0:
        return name, text
    return name, subprocess.run(['dotnet', str(work / (name.replace('-', '_') + '.exe'))], capture_output=True, text=True, timeout=120, cwd=work).stdout.strip()
with concurrent.futures.ThreadPoolExecutor(2) as pool:
    for name, text in pool.map(seen, [('lock-over-length', 'def n = "abc".Length; _ = n'), ('lock-over-text-equality', 'def q = name == "abc"; _ = q'),
                                      ('lock-over-own-property', 'def q = Tag; _ = q')]):
        print(('PASS: ' if text == 'True' else 'FAIL: ') + name, flush=True)
        if text != 'True':
            failed.append(name); print(text[-800:])

if failed:
    raise SystemExit(f'{len(failed)} logic race check(s) failed: ' + ', '.join(failed))
print('All logic race checks passed.')
