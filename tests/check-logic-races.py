#!/usr/bin/env python3
"""Logic races: the automatic lock is let go at every ordinary call, so a check or read before a call and a write after
it relies on no other thread writing that storage at the call. Each method's summary (in its DLL too) says what it writes
and relies on through its parameters; where code runs on several threads, each rely is held against everything that runs
at the same time. A writer there is a logic race: an error by default, `-logic-races:warning' or `off' lowers it."""
import argparse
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
    ('off', body(WITHDRAW + PAYER + TWO.format('Withdraw', 'Payer')), ['-logic-races:off'], ''),
]

failed = []
def compile(name, source, options):
    main = work / (name.replace('-', '_') + '.n')
    main.write_text(source)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(main), '-out:' + str(main.with_suffix('.exe')),
                        '-target-references:' + str(tc / 'references'), '-no-color'] + options,
                       capture_output=True, text=True, timeout=300, cwd=work)
    return r.returncode, r.stdout + r.stderr

for name, source, options, want in CASES:
    code, text = compile(name, source, options)
    if want.startswith('!'):
        ok = code != 0 and want[1:] in text
    elif want.startswith('~'):
        ok = code == 0 and want[1:] in text
    else:
        ok = code == 0 and 'logic race' not in text
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        failed.append(name); print(text[-1500:])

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

if failed:
    raise SystemExit(f'{len(failed)} logic race check(s) failed: ' + ', '.join(failed))
print('All logic race checks passed.')
