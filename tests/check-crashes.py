"""Code that always stops the program is warned about (N10015); code that only may, or never comes there, is not.

    check-crashes.py --toolchain DIR
"""
import argparse, concurrent.futures, os, shutil, subprocess, sys, tempfile
from pathlib import Path

a = argparse.ArgumentParser(); a.add_argument('--toolchain', required=True); a.add_argument('--only')
a = a.parse_args()
tc = Path(a.toolchain).resolve()
work = Path(tempfile.mkdtemp(prefix='nemerle-crashes-'))
# (name, source, what the one warning says; None: compiles without it, and prints "ran" first)
CASES = [
    ('index-below', 'F(a : array[int]) : int { def i = -1; a[i] }\nSystem.Console.WriteLine("ran");\n', ['outside the array']),
    ('divide', 'G(k : int) : int { def z = 0; k / z }\nSystem.Console.WriteLine("ran");\n', ['divides by zero']),
    ('remainder', 'G(k : int) : int { def z = 0; k % z }\nSystem.Console.WriteLine("ran");\n', ['divides by zero']),
    ('null', 'H() : int { def s : string = null; s.Length }\nSystem.Console.WriteLine("ran");\n', ['always null']),
    ('null-checked', 'K(s : string) : int { if (s == null) s.Length else 0 }\nSystem.Console.WriteLine("ran");\n', ['always null']),
    ('index-guarded', 'F(a : array[int], x : int) : int { if (x < 0) a[x] else 0 }\nSystem.Console.WriteLine("ran");\n', ['outside the array']),
    ('index-above', 'G() : int { def a = array[1, 2, 3]; a[3] }\nSystem.Console.WriteLine("ran");\n', ['outside the array']),
    ('overflow', 'G() : int { def a = int.MaxValue; a + 1 }\nSystem.Console.WriteLine("ran");\n', ['does not fit']),
    ('field-never-set', 'public class A { a : System.Text.StringBuilder; public this() { _ = a.Append(1) } }\nSystem.Console.WriteLine("ran");\n', ['always null']),
    ('endless', 'Up(n : int) : int { Up(n + 1) }\nSystem.Console.WriteLine("ran");\n', ["`Up' always calls itself"]),
    ('endless-both-ways', 'P(n : int) : int { if (n > 3) P(n - 1) else P(n + 1) }\nSystem.Console.WriteLine("ran");\n', ["`P' always calls itself"]),
    ('endless-property', 'public class T { public V : int { get { V } } }\nSystem.Console.WriteLine("ran");\n', ['always calls itself']),
    ('endless-method', 'public class T { public M() : void { M() } }\nSystem.Console.WriteLine("ran");\n', ["`M' always calls itself"]),
    ('after-many-guards', 'F(x : int, y : int) : int {\n  def r = match (x) {\n    | 0 when y > 0 => 0\n    | 1 when y > 1 => 1\n    | 2 when y > 2 => 2\n    | 3 when y > 3 => 3\n    | 4 when y > 4 => 4\n    | 5 when y > 5 => 5\n    | 6 when y > 6 => 6\n    | 7 when y > 7 => 7\n    | 8 when y > 8 => 8\n    | 9 when y > 9 => 9\n    | 10 when y > 10 => 10\n    | 11 when y > 11 => 11\n    | 12 when y > 12 => 12\n    | 13 when y > 13 => 13\n    | 14 when y > 14 => 14\n    | 15 when y > 15 => 15\n    | 16 when y > 16 => 16\n    | 17 when y > 17 => 17\n    | 18 when y > 18 => 18\n    | 19 when y > 19 => 19\n    | 20 when y > 20 => 20\n    | 21 when y > 21 => 21\n    | 22 when y > 22 => 22\n    | 23 when y > 23 => 23\n    | 24 when y > 24 => 24\n    | 25 when y > 25 => 25\n    | 26 when y > 26 => 26\n    | 27 when y > 27 => 27\n    | 28 when y > 28 => 28\n    | 29 when y > 29 => 29\n    | _ => 0 };\n  def z = r - r;\n  y / z }\nSystem.Console.WriteLine("ran");\n', ['divides by zero']),
    ('quiet-unknown', 'using System;\nA(a : array[int], i : int) : int { a[i] }\nB(k : int, z : int) : int { k / z }\nC(s : string) : int { s.Length }\nD() : int { def s : string = null; if (s == null) 0 else s.Length }\nE() : int { try { def z = 0; 1 / z } catch { | _ is DivideByZeroException => 7 } }\nG(x : int) : int { when (x > 5) when (x < 3) { def z = 0; return_(1 / z) } x }\nreturn_(x : int) : void { Console.WriteLine(x) }\nH() : int { def a = array[1, 2, 3]; mutable t = 0; foreach (x in a) t += x; for (mutable i = 0; i < a.Length; i++) t += a[i]; t }\nConsole.WriteLine("ran"); Console.WriteLine(D() + E() + G(4) + H() + A(array[1], 0) + B(4, 2) + C("a"));\npublic class Fields { a : System.Text.StringBuilder = System.Text.StringBuilder(); public this() { _ = a.Append(1) } public N : int { get { a.Length } } }\n', None),
    ('quiet-recursion', 'Down(n : int) : int { if (n <= 0) 0 else Down(n - 1) }\nStop(n : int) : int { when (n == 0) throw System.Exception(); Stop(n - 1) }\nKept() : void -> int { def f() { Kept()() } f }\nSafe(n : int) : int { try { Safe(n + 1) } catch { | _ => 1 } }\npublic class T { public virtual M() : void { M() } public Other(t : T) : void { when (t != null) t.Other(null) } public Next(t : T) : void { t.Next(this) } }\npublic class U : T { public override M() : void { base.M() } }\nLoop(n : int) : int { mutable i = 0; while (i < n) { i = Loop(i) + 1 } i }\nAnd(n : int) : bool { n == 0 || And(n - 1) }\nSystem.Console.WriteLine(if (Down(4) == 0) "ran" else "no");\n', None),
    ('quiet-property', 'public class T { n : int; public this(n : int) { this.n = n } public virtual V : int { get { V } } public Next : T { get { if (n > 0) T(n - 1) else null } } public Sum : int { get { if (Next == null) 0 else n + Next.Sum } } }\nSystem.Console.WriteLine(if (T(3).Sum == 6) "ran" else "no");\n', None),
    # (looking at the code settles no type the program has yet to settle)
    ('quiet-types-stay', 'public class E { public N : int; public this(n : int) { N = n } }\nThree(e : E) : object { mutable x = null; def p = (e, x); x = e; p }\nClamp(x : int) : int { mutable r = x; when (r > 10) r = 10; r }\ndef name = Three(E(1)).GetType().ToString();\nSystem.Console.WriteLine(if (name.EndsWith("+E]") && !name.Contains("Object")) "ran" else name);\n', None),
    # (one tuple for several parameters, and several arguments for one)
    ('tuple-for-one', 'F() : int { def f(a) { def (x, y) = a; if (x > 3) f(x - 3, y) else y } f(5, 1) + f(13, 33) }\nSystem.Console.WriteLine(if (F() == 34) "ran" else "no");\n', None),
    ('tuple-for-several', 'F() : int { def f(x, y) { if (x > 3) { def p = (x - 3, y); f(p) } else y } def q = (5, 1); f(q) }\nSystem.Console.WriteLine(if (F() == 1) "ran" else "no");\n', None),
    ('tuple-method', 'Fst(p : int * int) : int { def (a, _) = p; a }\nSnd(_ : int, b : int) : int { b }\nF() : int { def q = (1, 2); Fst(3, 4) + Snd(q) }\nSystem.Console.WriteLine(if (F() == 5) "ran" else "no");\n', None),
    ('tuple-divide', 'F(k : int) : int { def f(a) { def (x, y) = a; if (x > 3) f(x - 3, y) else k / y } f(5, 0) }\nSystem.Console.WriteLine("ran");\n', None),
    ('quiet-generated', 'public interface IA { Get() : int; Is(x : string) : bool; }\npublic class M { public Get() : int { 3 } public Is(x : string) : bool { x == null } }\npublic abstract class B : M, IA { }\npublic abstract class A0 : IA { public abstract Get() : int; public abstract Is(x : string) : bool; }\npublic abstract class A1 : A0, IA { }\nSystem.Console.WriteLine("ran");\n', None),
    ('quiet-wraps', 'I() : byte { def b : byte = 255; b + 1 }\nSystem.Console.WriteLine("ran");\n', None),
    ('quiet-other-constructor', 'public class A { a : string; public N : int; public this(x : string) { a = x } public this() { this("ab"); N = a.Length } }\nSystem.Console.WriteLine("ran");\n', None),
    ('quiet-loop-end', 'H() : int { def a = array[1, 2, 3]; mutable t = 0; for (mutable i = 0; i < a.Length; i++) t += a[i]; t }\nSystem.Console.WriteLine("ran");\n', None),
    ('quiet-late', 'mutable s : string = null;\nSet() : void { s = "ab" }\nLen() : int { s.Length }\nSet();\nSystem.Console.WriteLine(if (Len() == 2) "ran" else "no");\n', None),
    ('quiet-closure', 'F() : int { mutable s : string = null; def g() { s = "ab" } g(); s.Length }\nSystem.Console.WriteLine(if (F() == 2) "ran" else "no");\n', None),
    ('quiet-ref', 'Give(s : out string) : void { s = "ab" }\nF() : int { mutable s : string = null; Give(out s); s.Length }\nSystem.Console.WriteLine(if (F() == 2) "ran" else "no");\n', None),
]


def build(name, source, *extra):
    d = work / name; d.mkdir()
    shutil.copy(tc / 'Nemerle.dll', d)
    (d / 'main.n').write_text(source)
    r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), str(d / 'main.n'), '-out:' + str(d / 'main.exe'),
                        '-target-references:' + str(tc / 'references'), '-no-color', *extra],
                       capture_output=True, text=True, timeout=300, cwd=d, env=dict(os.environ, NEMERLE_CRASH_CHECK_DEBUG='1'))
    return d, r.returncode, r.stdout + r.stderr


def attempt(case):
    name, source, says = case
    d, code, out = build(name, source)
    told = [l for l in out.splitlines() if 'N10015' in l]
    if code: return name, False, out
    if says is not None: return name, len(told) == 1 and all(s in told[0] for s in says), out
    ran = subprocess.run(['dotnet', str(d / 'main.exe')], capture_output=True, text=True, timeout=60)
    return name, not told and ran.stdout.startswith('ran'), out + ran.stdout + ran.stderr


failed = []
def check(name, ok, detail):
    print(('PASS: ' if ok else 'FAIL: ') + name + ('' if ok else '\n' + detail[-1200:]), flush=True)
    if not ok: failed.append(name)


try:
    chosen = [c for c in CASES if a.only is None or c[0].startswith(tuple(a.only.split(',')))]
    with concurrent.futures.ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as pool:
        for name, ok, detail in pool.map(attempt, chosen): check(name, ok, detail)
    if a.only is None:
        source = CASES[1][1]
        _, code, out = build('nowarn', source, '-nowarn:10015')
        check('-nowarn:10015', code == 0 and 'N10015' not in out, out)
        _, code, out = build('aserror', source, '-warnaserror')
        check('-warnaserror', code != 0 and 'N10015' in out, out)
        # a file whose code is reused says its warnings again
        d = work / 'incremental'; d.mkdir()
        (d / 'alpha.n').write_text('public class Alpha { public static Bad(k : int) : int { def z = 0; k / z } }\n')
        (d / 'beta.n').write_text('public class Beta { public static Good(k : int) : int { k + 1 } }\n')
        def again():
            r = subprocess.run(['dotnet', str(tc / 'ncc.exe'), 'alpha.n', 'beta.n', '-target:library', '-out:x.dll', '-incremental:state',
                                '-target-references:' + str(tc / 'references'), '-no-color'], cwd=d, capture_output=True, text=True,
                               timeout=300, env=dict(os.environ, NEMERLE_INCREMENTAL_DEBUG='1'))
            return r.stdout + r.stderr
        outs = [again(), again()]
        (d / 'beta.n').write_text((d / 'beta.n').read_text().replace('k + 1', 'k + 2')); outs.append(again())
        (d / 'alpha.n').write_text((d / 'alpha.n').read_text().replace('z = 0', 'z = 3')); outs.append(again())
        check('incremental: said again when reused', [o.count('N10015') for o in outs] == [1, 1, 1, 0]
              and '2 of 2 files reused' in outs[1] and '1 of 2 files reused' in outs[2], '\n----\n'.join(outs))
finally:
    shutil.rmtree(work, ignore_errors=True)
print('Failed: ' + ', '.join(failed) if failed else 'All crash checks passed.')
sys.exit(1 if failed else 0)
