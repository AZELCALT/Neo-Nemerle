#!/usr/bin/env python3
"""`match' takes the first case that fits: certain shapes, and random matches compared with the same tests written as a
chain of `if's. (What is known of a value after one case must not rule out a later one that may fit.)"""

import argparse
import concurrent.futures
import pathlib
import random
import shutil
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--toolchain', type=pathlib.Path, required=True)
p.add_argument('--seeds', type=int, default=4, help='how many random programs')
p.add_argument('--first', type=int, default=1, help='the first seed')
p.add_argument('--matches', type=int, default=40, help='matches in each')
options = p.parse_args()
tc = options.toolchain.resolve()
work = pathlib.Path(tempfile.mkdtemp(prefix='nemerle-match-'))
shutil.copy(tc / 'Nemerle.dll', work)

SHAPES = '''interface IM { }
class MB : IM { public this() {} }
class MO : IM { public this() {} }
class P { public this() {} }
class Q : P { public this() { base() } }
interface IN { }
class N : IM, IN { public this() {} }
variant V { | X | Y { a : int } }
A(o : object, r : bool) : string { match (o) { | _ is IM when r => "1" | _ is MB => "right" | _ is IM => "WRONG" | _ => "other" } }
B(o : object, r : bool) : string { match (o) { | _ is IM when r => "1" | _ is IM when r => "2" | _ is MB => "right" | _ is IM => "WRONG" | _ => "other" } }
C(o : object * int, r : bool) : string { match (o) { | (_ is IM, _) when r => "1" | (_ is MB, _) => "right" | (_ is IM, _) => "WRONG" | _ => "other" } }
D(o : P, r : bool) : string { match (o) { | _ : P when r => "1" | _ is Q => "right" | _ => "WRONG" } }
E(o : object, r : bool) : string { match (o) { | _ is IM when r => "1" | _ is IN => "right" | _ => "WRONG" } }
F(o : object, r : bool) : string { match (o) { | V.X when r => "1" | V.X => "x" | V.Y => "y" | null => "WRONG" | _ => "right" } }
G(o : System.Collections.Generic.IEnumerable[int]) : string { match (o) { | [] => "1" | _ :: _ => "2" | null => "WRONG" | _ => "right" } }
J(o : object, r : string) : string { match (o) { | _ is MB when r != null => "1" | m when m != null && !(m is MB) && r != null => "right" | _ => "WRONG" } }
H(o : V, r : bool) : string { match (o) { | V.Y(1) when r => "1" | V.Y(2) => "2" | V.X => "x" | V.Y(1) => "right" | _ => "WRONG" } }
System.Console.WriteLine(string.Join(" ", array[A(MB(), false), B(MB(), false), C((MB(), 1), false), D(Q(), false), E(N(), false), F("text", false), G(array[1]), H(V.Y(1), false), J(MO(), "")]));
'''

DECL='''using Nemerle.Imperative;
using Nemerle.Collections;
interface I1 { } interface I2 { } interface I3 : I1 { }
class A : I1 { public mutable f : int = 1; public this() {} } class B : A { public this() { base() } } class C : A, I2 { public this() { base() } }
'''+'''sealed class S : I2 { public this() {} } class D : I3 { public this() {} } class G['a] : I1 { public this() {} } class H : G[int] { public this() { base() } }
public variant V : I2 { | X | Y { a : int; b : object } | W { v : V } }
public struct TS : I1 { public q : int }
'''
types=['I1','I2','I3','A','B','C','S','D','H','string','int','TS','V','System.IComparable','G[int]']
vals=['A()','B()','C()','S()','D()','H()','G.[int]()','G.[string]()','"abc"','"x"','1','2','TS()','V.X()','V.Y(1, "abc")','V.Y(2, B())','V.Y(1, null)','V.W(V.X())','V.W(V.Y(2, C()))','null','(1, B())','1.5','([null] : list[object])','(["q", null] : list[object])','([] : list[object])','[5]']
def pat(kind,d=0):
    # (pattern, condition over expression e)
    r=random.random()
    if kind=='V':
        o=random.choice('XYWY')
        if r<0.12 or d>2: return '_',lambda e:'true'
        if r<0.25:
            t=random.choice(['I2','I1','object'][:2]); return '_ is '+t,lambda e:f'({e} is {t})'
        if o=='X': return 'V.X',lambda e:f'({e} is V.X)'
        if o=='W':
            p,c=pat('V',d+1); return f'V.W({p})',lambda e:f'({e} is V.W && {c(f"({e} :> V.W).v")})'
        p,c=pat('int',d+1); q,k=pat('object',d+1)
        return f'V.Y({p}, {q})',lambda e:f'({e} is V.Y && {c(f"({e} :> V.Y).a")} && {k(f"({e} :> V.Y).b")})'
    if kind=='int':
        if r<0.4: return '_',lambda e:'true'
        n=random.choice([1,2]); return str(n),lambda e:f'({e} == {n})'
    if d<2 and r<0.1: return '_',lambda e:'true'
    if d < 2 and r > 0.6:
        if r > 0.85:
            q = random.choice(['[]','_ :: _','null :: _']); return q,{'[]':lambda e:f'({e} is list[object] && ({e} :> list[object]).IsEmpty)','_ :: _':lambda e:f'({e} is list[object] && !({e} :> list[object]).IsEmpty)','null :: _':lambda e:f'({e} is list[object] && !({e} :> list[object]).IsEmpty && ({e} :> list[object]).Head == null)'}[q]
        while True:
            p,c=pat('V',2)
            if p.startswith('V.'): return p,c
    if r<0.18: return 'null',lambda e:f'({e} == null)'
    t=random.choice(types); return '_ is '+t,lambda e:f'({e} is {t})'

def program(seed):
    random.seed(seed)
    N = options.matches
    src = DECL + 'mutable total : int = 0;\nmutable bad : int = 0;\n'
    for i in range(N):
        kind=random.choice(['object','object','V','pair'])
        ty={'object':'object','V':'V','pair':'object * object'}[kind]
        m=[];c='"none"'; arms=[]
        for k in range(random.randint(2,7)):
            if kind=='pair':
                a,ca=pat('object'); b,cb=pat('object'); p=f'({a}, {b})'; cond=(lambda ca,cb:f'({ca("x")} && {cb("y")})')(ca,cb)
            else: p,cc=pat(kind); cond=cc('o')
            g=random.choice(['','','g','!g','h','g && h'])
            if random.random() < 0.3:
                # (a condition with a match inside it, which the tree may need in more than one place)
                v,t='x' if kind=='pair' else 'o',random.choice(['I2','V.Y'] if kind=='V' else types)
                g=random.choice([f'{v} != null && !({v} is {t}) && g',f'!({v} is {t})',f'(match ({v}) {{ | _ is {t} => h | _ => g }})',f'(h || [1, 2].Exists(n => n == 2 && {v} is {t}))'])
            arms.append((p,cond,g))
        m=' '.join(f'| {p}{" when "+g if g else ""} => "{k}"' for k,(p,_,g) in enumerate(arms))+' | _ => "none"'
        for k,(p,cond,g) in reversed(list(enumerate(arms))): c=f'if ({cond}{" && ("+g+")" if g else ""}) "{k}" else '+c
        par='x : object, y : object' if kind=='pair' else 'o : '+ty; sc='(x, y)' if kind=='pair' else 'o'
        src+=f'M{i}({par}, g : bool, h : bool) : string {{ match ({sc}) {{ {m} }} }}\nR{i}({par}, g : bool, h : bool) : string {{ {c} }}\n'
        vs=[v for v in vals if kind!='V' or v.startswith('V.') or v=='null']
        src+=f'T{i}() : void {{ foreach (g in [true, false]) foreach (h in [true, false]) '
        lst='['+', '.join(f'({v} : {"V" if kind=="V" else "object"})' for v in vs)+']'
        if kind=='pair': src+=f'foreach (x in {lst}) foreach (y in {lst}) {{ total++; def (m, r) = (M{i}(x, y, g, h), R{i}(x, y, g, h)); when (m != r) {{ bad++; when (bad < 4) System.Console.WriteLine($"BAD M{i} $(x) $(y) $g $h: $m not $r") }} }} }}\n'
        else: src+=f'foreach (o in {lst}) {{ total++; def (m, r) = (M{i}(o, g, h), R{i}(o, g, h)); when (m != r) {{ bad++; when (bad < 4) System.Console.WriteLine($"BAD M{i} $(o) $g $h: $m not $r") }} }} }}\n'
    src+=''.join(f'T{i}();\n' for i in range(N))+'System.Console.WriteLine($"seed %d total $total bad $bad");\n'%seed
    return src

def run(name, source):
    f = work / (name + '.n')
    f.write_text(source)
    r = subprocess.run([tc / 'ncc', f, '-no-color', '-nowarn:10013,168', '-out:' + str(work / (name + '.exe'))], capture_output=True, text=True)
    if r.returncode: return (r.stdout + r.stderr)[-3000:]
    r = subprocess.run(['dotnet', work / (name + '.exe')], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()

failed = []
def check(name, ok, detail):
    print(('PASS: ' if ok else 'FAIL: ') + name, flush=True)
    if not ok:
        print(detail[-3000:], flush=True)
        failed.append(name)

out = run('shapes', SHAPES)
check('shapes', out == ' '.join(['right'] * 9), out)
programs = [(s, program(s)) for s in range(options.first, options.first + options.seeds)]
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    for (seed, _), out in zip(programs, pool.map(lambda x: run('random%d' % x[0], x[1]), programs)):
        check('random matches, seed %d' % seed, out.endswith(' bad 0'), out)
if failed: raise SystemExit('Failed: ' + ', '.join(failed))
print('All match checks passed.')
shutil.rmtree(work, ignore_errors=True)
