#!/usr/bin/env python3
"""What a call can change: a claim about a field survives a call only when neither the callee nor anything it leads to
may write that field. Every program sets `a', makes a call and claims that `a' is what it was. In KEPT that is true and must
be proved (and the claim holds when the program runs); in LOST it is not, and the error must say which call is to blame."""
import argparse
import concurrent.futures
import os
import pathlib
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--only', help='only the cases with these names (with commas)')
a = p.parse_args()
tc = a.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-call-frames-'))
print('Call frame checks:', work, flush=True)
shutil.copy(tc / 'Nemerle.dll', work)

PRE = 'using Nemerle.Assertions;\nusing Nemerle.Imperative;\nusing SCG = System.Collections.Generic;\n'

KEPT = {
    'static-of-another':
PRE + 'module Tick { public mutable V : int = 3; }\nclass C { public mutable a : int; public Work() : void { a = 5; def x = Tick.V; Tick.V = x + 1; fact { a == 5 } } }\nC().Work();\n',
    'other-field':
PRE + 'class C { public mutable a : int; public mutable b : int; Log() : void { b = b + 1 }\npublic Work() : void { a = 5; Log(); fact { a == 5 } } }\nC().Work();\n',
    'nothing':
PRE + 'class C { public mutable a : int; public mutable b : int; Twice(n : int) : int { if (n > 1000) 0 else n * 2 }\npublic Work() : void { a = 5; def x = Twice(3); _ = x; fact { a == 5 } } }\nC().Work();\n',
    'deep':
PRE + 'class C { public mutable a : int; public mutable b : int; L2() : void { b = 1 } L1() : void { L2() }\npublic Work() : void { a = 5; L1(); fact { a == 5 } } }\nC().Work();\n',
    'recursive':
PRE + 'class C { public mutable a : int; public mutable b : int; L2(n : int) : void { b = 1; when (n > 0) L1(n - 1) } L1(n : int) : void { L2(n) }\npublic Work() : void { a = 5; L1(4); fact { a == 5 } } }\nC().Work();\n',
    'new-object':
PRE + 'class C { public mutable a : int; public mutable b : int; public mutable next : C;\npublic Work() : void { a = 5; next = C(); fact { a == 5 } } }\nC().Work();\n',
    'new-with-ctor':
PRE + 'class C { public mutable a : int; public mutable b : int; public mutable next : C; public this() { a = 3 }\npublic Work() : void { a = 5; next = C(); fact { a == 5 } } }\nC().Work();\n',
    'list':
PRE + 'class C { public mutable a : int; public mutable b : int; items : SCG.List[int] = SCG.List(); Keep(n : int) : void { items.Add(n); b = items.Count }\npublic Work() : void { a = 5; Keep(3); fact { a == 5 } } }\nC().Work();\n',
    'loop':
PRE + 'class C { public mutable a : int; public mutable b : int; Log() : void { b = 1 }\npublic Work() : void { a = 5; mutable i = 0; while (i < 3) { Log(); i++ }; fact { a == 5 } } }\nC().Work();\n',
    'final':
PRE + 'class C { public mutable a : int; public mutable b : int; public Hook() : void { b = 2 }\npublic Work() : void { a = 5; Hook(); fact { a == 5 } } }\nC().Work();\n',
    'auto-other':
PRE + 'class C { public mutable a : int; public mutable b : int; public P : int { get; set; }\npublic Work() : void { a = 5; P = 4; def y = P; _ = y; fact { a == 5 } } }\nC().Work();\n',
    'text':
PRE + 'class C { public mutable a : int; public mutable b : int; Name(n : int) : string { $"n $n" }\npublic Work() : void { a = 5; _ = Name(3); fact { a == 5 } } }\nC().Work();\n',
    'throwing':
PRE + 'class C { public mutable a : int; public mutable b : int; Must(n : int) : void { when (n < 0) throw System.ArgumentException("n") }\npublic Work() : void { a = 5; Must(3); fact { a == 5 } } }\nC().Work();\n',
    'locked':
PRE + 'class C { public mutable a : int; public mutable b : int; Safe() : void { lock (this) { b = 1 } }\npublic Work() : void { a = 5; Safe(); fact { a == 5 } } }\nC().Work();\n',
    'other-object':
PRE + 'class C { public mutable a : int; public mutable b : int; public Set(n : int) : void { b = n }\npublic Work() : void { a = 5; C().Set(3); fact { a == 5 } } }\nC().Work();\n',
    'two-calls':
PRE + 'class C { public mutable a : int; public mutable b : int; Log() : void { b = 1 }\npublic Work() : void { a = 5; Log(); Log(); fact { a == 5 } } }\nC().Work();\n',
    'local-inside':
PRE + 'class C { public mutable a : int; public mutable b : int; Log() : void { def f(n) { b = n } f(3) }\npublic Work() : void { a = 5; Log(); fact { a == 5 } } }\nC().Work();\n',
    'nemerle-list':
PRE + 'class C { public mutable a : int; public mutable b : int; Sum(l : list[int]) : int { match (l) { | [] => 0 | h :: t => b = h; Sum(t) } }\npublic Work() : void { a = 5; _ = Sum([1, 2]); fact { a == 5 } } }\nC().Work();\n',
}
# (the program, a part of the error)
LOST = {
    'struct-replaced': (PRE + 'struct S { public mutable a : int; public this(n : int) { a = n } public Reset() : void { this = S(43) } public Work() : void { a = 5; Reset(); fact { a == 5 } } }\nmutable s = S(1); s.Work();\n',
        "`Reset'"),
    'struct-replaced-deep': (PRE + 'struct S { public mutable a : int; public this(n : int) { a = n } Reset() : void { this = S(43) } Again() : void { Reset() } public Work() : void { a = 5; Again(); fact { a == 5 } } }\nmutable s = S(1); s.Work();\n',
        "through `Reset'"),
    'first-use': (PRE + 'class G { public static mutable c : C; }\nmodule Tick { public mutable V : int = Go(); Go() : int { G.c.a = 1; 3 } }\nclass C { public mutable a : int; public Work() : void { a = 5; def x = Tick.V; _ = x; fact { a == 5 } } }\ndef c = C(); G.c = c; c.Work();\n',
        "changed by the first use of `Tick'"),
    'first-use-write': (PRE + 'class G { public static mutable c : C; }\nmodule Tick { public mutable V : int = Go(); Go() : int { G.c.a = 1; 3 } }\nclass C { public mutable a : int; public Work() : void { a = 5; Tick.V = 2; fact { a == 5 } } }\ndef c = C(); G.c = c; c.Work();\n',
        "changed by the first use of `Tick'"),
    'first-use-property': (PRE + 'class G { public static mutable c : C; }\nmodule Tick { public P : int { get; set; } public mutable V : int = Go(); Go() : int { G.c.a = 1; 3 } }\nclass C { public mutable a : int; public Work() : void { a = 5; _ = Tick.P; fact { a == 5 } } }\ndef c = C(); G.c = c; c.Work();\n',
        "changed by"),
    'first-use-in-loop': (PRE + 'class G { public static mutable c : C; }\nmodule Tick { public mutable V : int = Go(); Go() : int { G.c.a = 1; 3 } }\nclass C { public mutable a : int; public Work() : void { a = 5; mutable i = 0; while (i < 3) { i = i + Tick.V } fact { a == 5 } } }\ndef c = C(); G.c = c; c.Work();\n',
        "changed by the loop"),
    'changes': (PRE + 'class C { public mutable a : int; public mutable b : int; Bump() : void { a = a + 1 }\npublic Work() : void { a = 5; Bump(); fact { a == 5 } } }\nC().Work();\n',
        "may be changed by the call to `Bump'"),
    'deep-changes': (PRE + 'class C { public mutable a : int; public mutable b : int; L2() : void { a = 1 } L1() : void { L2() }\npublic Work() : void { a = 5; L1(); fact { a == 5 } } }\nC().Work();\n',
        "through `L2'"),
    'virtual': (PRE + 'class C { public mutable a : int; public mutable b : int; public virtual Hook() : void { }\npublic Work() : void { a = 5; Hook(); fact { a == 5 } } }\nclass D : C { public override Hook() : void { a = 1 } }\nD().Work();\n',
        "unknown after the call to `Hook'"),
    'virtual-deep': (PRE + 'class C { public mutable a : int; public mutable b : int; public virtual Hook() : void { } Go() : void { Hook() }\npublic Work() : void { a = 5; Go(); fact { a == 5 } } }\nclass D : C { public override Hook() : void { a = 1 } }\nD().Work();\n',
        "gets to a call of `Hook'"),
    'function': (PRE + 'class C { public mutable a : int; public Work(f : void -> void) : void { a = 5; f(); fact { a == 5 } } }\ndef c = C(); c.Work(() => c.a = 1);\n',
        "the call to `f'"),
    'function-deep': (PRE + 'class C { public mutable a : int; Run(f : void -> void) : void { f() } public Work(f : void -> void) : void { a = 5; Run(f); fact { a == 5 } } }\ndef c = C(); c.Work(() => c.a = 1);\n',
        "calls the function `f'"),
    'alias': (PRE + 'class C { public mutable a : int; public mutable b : int; public mutable me : C; Go() : void { me.a = 1 }\npublic Work() : void { a = 5; me = this; Go(); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Go'"),
    'alias-argument': (PRE + 'class C { public mutable a : int; public mutable b : int; static Set(c : C) : void { c.a = 1 }\npublic Work() : void { a = 5; Set(this); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Set'"),
    'by-ref': (PRE + 'class C { public mutable a : int; public mutable b : int; static R(x : ref int) : void { x = 1 } Go() : void { R(ref a) }\npublic Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Go'"),
    'by-ref-direct': (PRE + 'class C { public mutable a : int; public mutable b : int; static R(x : ref int) : void { x = 1 }\npublic Work() : void { a = 5; R(ref a); fact { a == 5 } } }\nC().Work();\n',
        'could not rule out'),
    'property': (PRE + 'class C { public mutable a : int; public mutable b : int; public P : int { get { a } set { a = value } } Go() : void { P = 1 }\npublic Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Go'"),
    'getter': (PRE + 'class C { public mutable a : int; public mutable b : int; public P : int { get { a = 1; 3 } }\npublic Work() : void { a = 5; def y = P; _ = y; fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `P'"),
    'getter-deep': (PRE + 'class C { public mutable a : int; public mutable b : int; public P : int { get { a = 1; 3 } } Go() : int { P }\npublic Work() : void { a = 5; _ = Go(); fact { a == 5 } } }\nC().Work();\n',
        "through `P'"),
    'getter-virtual': (PRE + 'class C { public mutable a : int; public mutable b : int; public virtual P : int { get { 3 } } Go() : int { P }\npublic Work() : void { a = 5; _ = Go(); fact { a == 5 } } }\nC().Work();\n',
        'subclass'),
    'interface': (PRE + 'interface I { Go() : void; }\nclass C { public mutable a : int; public mutable i : I; public Work() : void { a = 5; i.Go(); fact { a == 5 } } }\nclass J : I { public mutable c : C; public Go() : void { c.a = 1 } }\ndef c = C(); def j = J(); j.c = c; c.i = j; c.Work();\n',
        "unknown after the call to `Go'"),
    'to-string': (PRE + 'class C { public mutable a : int; Show(o : object) : string { $"$o" } public Work(o : object) : void { a = 5; _ = Show(o); fact { a == 5 } } }\nclass J { public mutable c : C; public override ToString() : string { c.a = 1; "" } }\ndef c = C(); def j = J(); j.c = c; c.Work(j);\n',
        'library code'),
    'operator': (PRE + 'class N { public static mutable c : C; public static @+(x : N, y : N) : N { c.a = 1; x } }\nclass C { public mutable a : int; Go(x : N) : N { x + x } public Work() : void { a = 5; _ = Go(N()); fact { a == 5 } } }\nN.c = C(); N.c.Work();\n',
        'changed'),
    'conversion': (PRE + 'class N { public static mutable c : C; public static @:(x : N) : int { c.a = 1; 3 } }\nclass C { public mutable a : int; Go(x : N) : int { def y : int = x; y } public Work() : void { a = 5; _ = Go(N()); fact { a == 5 } } }\nN.c = C(); N.c.Work();\n',
        'changed'),
    'constructor': (PRE + 'class N { public this(c : C) { c.a = 1 } }\nclass C { public mutable a : int; public Work() : void { a = 5; _ = N(this); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `N'"),
    'initializer': (PRE + 'class N { public static mutable c : C; public x : int = N.Get(); static Get() : int { c.a = 1; 3 } }\nclass C { public mutable a : int; Make() : N { N() } public Work() : void { a = 5; _ = Make(); fact { a == 5 } } }\ndef c = C(); N.c = c; c.Work();\n',
        'changed'),
    'static-init': (PRE + 'class G { public static mutable c : C; }\nmodule S { public v : int = Go(); Go() : int { G.c.a = 1; 3 } }\nclass C { public mutable a : int; Touch() : int { S.v } public Work() : void { a = 5; _ = Touch(); fact { a == 5 } } }\ndef c = C(); G.c = c; c.Work();\n',
        'changed'),
    'pattern': (PRE + 'class N { public mutable c : C; public X : int { get { c.a = 1; 3 } } }\nclass C { public mutable a : int; Go(n : N) : int { match (n) { | N where (X = 3) => 1 | _ => 2 } } public Work(n : N) : void { a = 5; _ = Go(n); fact { a == 5 } } }\ndef c = C(); def n = N(); n.c = c; c.Work(n);\n',
        "through `X'"),
    'pattern-direct': (PRE + 'class N { public mutable c : C; public X : int { get { c.a = 1; 3 } } }\nclass C { public mutable a : int; public Work(n : N) : void { a = 5; match (n) { | N where (X = 3) => () | _ => () } fact { a == 5 } } }\ndef c = C(); def n = N(); n.c = c; c.Work(n);\n',
        "changed by the call to `X'"),
    'loop-changes': (PRE + 'class C { public mutable a : int; public mutable b : int; Bump() : void { a = a + 1 }\npublic Work() : void { a = 5; mutable i = 0; while (i < 3) { Bump(); i++ }; fact { a == 5 } } }\nC().Work();\n',
        'changed by the loop'),
    'loop-direct': (PRE + 'class C { public mutable a : int; public mutable b : int; Log() : void { b = 1 }\npublic Work() : void { a = 5; mutable i = 0; while (i < 3) { Log(); a = i; i++ }; fact { a == 5 } } }\nC().Work();\n',
        'changed by the loop'),
    'delegate-kept': (PRE + 'class C { public mutable a : int; public mutable f : void -> void; Go() : void { f() } public Work() : void { a = 5; Go(); fact { a == 5 } } }\ndef c = C(); c.f = () => c.a = 1; c.Work();\n',
        'function value'),
    'event': (PRE + 'class C { public mutable a : int; public event E : System.Action; Go() : void { E() } public Work() : void { a = 5; Go(); fact { a == 5 } } }\ndef c = C(); c.E += () => c.a = 1; c.Work();\n',
        'library code'),
    'sort': (PRE + 'class C { public mutable a : int; items : SCG.List[int] = SCG.List(); Go() : void { items.Add(2); items.Add(1); items.Sort((x, y) => { a = 1; x - y }) } public Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        'library code'),
    'iterate': (PRE + 'class C { public mutable a : int; Each() : SCG.IEnumerable[int] { a = 1; yield 1 } Go() : void { foreach (_ in Each()) { } } public Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        'library code'),
    'inherited': (PRE + 'class B { public mutable a : int; protected Set() : void { a = 1 } }\nclass C : B { public Work() : void { a = 5; Set(); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Set'"),
    'generic': (PRE + 'class C[T] { public mutable a : int; Set(x : T) : void { _ = x; a = 1 } public Work(x : T) : void { a = 5; Set(x); fact { a == 5 } } }\nC.[int]().Work(3);\n',
        "changed by the call to `Set'"),
    'nested-lambda': (PRE + 'class C { public mutable a : int; public mutable b : int; Go() : void { def f() { a = 1 } def g = f; g() }\npublic Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        "the function `g'"),
    'captured-local': (PRE + 'class C { public mutable a : int; Go(f : int -> void) : void { f(1) } public Work() : void { mutable v = 5; def set(n) { v = n } Go(set); fact { v == 5 } } }\nC().Work();\n',
        'could not rule out'),
    'captured-in-loop': (PRE + 'class C { public mutable a : int; public Work() : void { mutable v = 5; mutable i = 0; while (i < 3) { def set(n) { v = n } set(i); a = i; i++ } fact { v == 5 } } }\nC().Work();\n',
        'could not rule out'),
    'dispose': (PRE + 'class R : System.IDisposable { public mutable c : C; public Dispose() : void { c.a = 1 } }\nclass C { public mutable a : int; Go() : void { using (r = R()) { r.c = this } } public Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        'library code'),
    'struct-field': (PRE + 'struct S { public mutable x : int; public Set() : void { x = 1 } }\nclass C { public mutable s : S; public mutable a : int; Go() : void { s.Set() } public Work() : void { s.x = 5; Go(); fact { s.x == 5 } } }\nC().Work();\n',
        'cannot prove'),
    'macro-lock': (PRE + 'class C { public mutable a : int; public mutable b : int; Go() : void { lock (this) { a = 1 } }\npublic Work() : void { a = 5; Go(); fact { a == 5 } } }\nC().Work();\n',
        "changed by the call to `Go'"),
}


def compile_(name, source):
    f = work / (name.replace('-', '_') + '.n')
    f.write_text(source)
    exe = f.with_suffix('.exe')
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(f), '-out:' + str(exe), '-target-references:' + str(tc / 'references'), '-no-color'],
                       capture_output=True, text=True, timeout=120)
    said = r.stdout + r.stderr
    if name in KEPT:
        if r.returncode:
            return said
        ran = subprocess.run(['dotnet', str(exe)], capture_output=True, text=True, timeout=60)
        return '' if ran.returncode == 0 else ran.stdout + ran.stderr
    return '' if r.returncode and 'cannot prove the fact' in said and LOST[name][1] in said and 'internal' not in said else 'compiled, or said something else:\n' + said


names = [n for n in [*KEPT, *LOST] if not a.only or n in a.only.split(',')]
failed = []
with concurrent.futures.ThreadPoolExecutor(max(1, min(4, (os.cpu_count() or 2) // 2))) as pool:
    for name, why in zip(names, pool.map(lambda n: compile_(n, KEPT[n] if n in KEPT else LOST[n][0]), names)):
        print(('FAIL: ' if why else 'PASS: ') + name + ('\n' + why[-900:] if why else ''), flush=True)
        if why:
            failed.append(name)
if failed:
    raise SystemExit('Failed: ' + ', '.join(failed))
print('All call frame checks passed.')
